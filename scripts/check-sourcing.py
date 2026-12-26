#!/usr/bin/env python3
"""Offline sourcing regression tests. Fixtures stay inside a temporary project."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from directing import compile_plan, probe, rank
from screening import PASSES, TESTS, plan_hash
from visuals import find, route, verify, save_results

HERE = Path(__file__).resolve().parent


def shot(task='illustration', **extra):
    return dict(dict(visual_task=task, visual_source='diagram', out_in=0, out_out=1,
                     visual_action='纸箱合上', spoken_text='看到封口了。'), **extra)


class Sourcing(unittest.TestCase):
    def setUp(self):
        project = TemporaryDirectory()
        self.addCleanup(project.cleanup)
        self.root = Path(project.name)
        self.board = self.root/'storyboard.json'
        self.scene = shot()
        self.doc = dict(fps=30, frames=30, scenes=[self.scene])
        self.web = self.mock('web_visuals.search')
        self.archive = self.mock('archive_visuals.search')

    def mock(self, name):
        stub = patch(name, return_value={'results': []})
        self.addCleanup(stub.stop)
        return stub.start()

    def store(self, entry, data):
        path = self.root/entry
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding='utf-8')
        return path

    def audit(self):
        return verify(self.store(self.board, self.doc))['sourcing']

    def cli(self, command, *args, error=None):
        result = subprocess.run([sys.executable, '-B', HERE/command, *args], cwd=self.root,
                                text=True, capture_output=True, timeout=30)
        if error:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(error, result.stderr)
        else:
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)

    def picture(self, origin='record', via='local'):
        from PIL import Image
        path = self.root/'image.png'
        Image.new('RGB', (96, 54), 'orange').save(path)
        mat = dict(path=path.name, via=via, origin=origin, source='测试素材', basis='凭证第2栏')
        self.scene.update(visual_source=path.name, materials=[mat])
        return path, mat

    def test_default_scout_skips_holds_and_never_infers_public_terms(self):
        self.doc['scenes'] = [shot('pause'), shot('viewpoint'), shot(queries=['private']),
                              shot('data', demo=True), shot('evidence'), shot('operation')]
        rows = self.cli('cut-room.py', 'scout', self.store(self.board, self.doc), '-')
        self.assertEqual([r['scene'] for r in rows], [3, 4, 5, 6])
        self.assertEqual(rows[0]['production']['web_kinds'], ['video', 'image'])
        with self.assertRaisesRegex(ValueError, 'public_queries'):
            find(rows, 2, False, None)
        self.web.assert_not_called()
        self.archive.assert_not_called()
        jobs = find(rows, 2, False, [4, 5, 6])
        self.assertTrue(all(j['status'] == 'primary-required' and not j['make_now'] for j in jobs))

    def test_blind_edit_does_not_mean_offline(self):
        self.doc.update(blind=True)
        self.scene.update(media_need='image', public_queries=['box'], queries=['private'], create_now=True)
        self.web.return_value = {'results': [dict(title='Cardboard box', source_url='https://example.org/a')]}
        row = route(self.scene, 1, [], self.doc)
        job = find([row], 1, False, None)[0]
        self.assertEqual(job['status'], 'review')
        self.assertFalse(job['make_now'])
        self.assertEqual(self.web.call_args.args[0].query, 'box')
        self.assertNotIn('private', json.dumps(job))
        self.assertEqual(compile_plan(self.doc, 'script', 'explain')['scenes'][0]['sourcing'], 'compare')

    def test_no_silent_global_shortcut_or_expansion(self):
        self.doc.update(allow_web=False)
        self.scene.update(allow_web=True, public_queries=['box'], demo=True)
        with self.assertRaisesRegex(ValueError, 'web_reason'):
            self.audit()
        with self.assertRaisesRegex(ValueError, 'web_reason'):
            compile_plan(self.doc, 'script', 'trust')
        self.cli('cut-room.py', 'scout', self.board, '-', error='web_reason')
        self.doc.update(web_reason='privacy')
        row = route(self.scene, 1, [], self.doc)
        self.assertEqual(find([row], 2, False, None)[0]['status'], 'local-only')
        self.assertEqual(self.audit(), {'local': 1})
        self.web.assert_not_called()
        self.archive.assert_not_called()
        self.doc['allow_web'] = 0
        with self.assertRaisesRegex(ValueError, '布尔'):
            self.audit()

    def test_bad_batch_sends_nothing(self):
        good = route(shot(public_queries=['box']), 1, [])
        for q in ('secret@example.org', 'https://example.org', '/work/avatar', '123456', 'bad\nword'):
            with self.subTest(query=q), self.assertRaises(ValueError):
                find([good, route(shot(public_queries=[q]), 2, [])], 2, False, None)
        self.web.assert_not_called()
        self.archive.assert_not_called()

    def test_incremental_search_keeps_other_scenes_and_rejects_wrong_output(self):
        rows = [route(shot(media_need='image', public_queries=[q]), n, [])
                for n, q in enumerate(['box', 'road'], 1)]
        dest = self.root/'checks/online.json'
        self.web.return_value = dict(results=[], lookup='Commons REST', notes=['first endpoint busy'])
        save_results(dest, find(rows, 2, False, [1]), [1])
        save_results(dest, find(rows, 2, False, [2]), [2])
        results = json.loads(dest.read_text())
        self.assertEqual([row['scene'] for row in results], [1, 2])
        log = results[0]['attempts'][0]
        self.assertEqual((log['via'], log['status']), ('Commons REST', 'ok'))
        self.assertTrue(log['notes'])
        self.store(self.board, self.doc)
        with self.assertRaisesRegex(ValueError, '其他内容'):
            save_results(self.board, results, None)
        self.assertEqual(json.loads(self.board.read_text()), self.doc)
        with self.assertRaisesRegex(ValueError, '原句'):
            route(shot(public_queries=['看到封口了。']), 1, [])

    def test_limited_provider_and_video_fallback(self):
        self.web.side_effect = HTTPError('', 429, 'busy', {}, None)
        self.archive.return_value = {'results': [dict(title='box', source_url='https://example.org/b')]}
        rows = [route(shot(media_need='video', public_queries=[q]), n, [])
                for n, q in enumerate(['box', 'boxes', 'box'], 1)]
        jobs = find(rows, 1, False, None)
        self.assertEqual((self.web.call_count, self.archive.call_count), (1, 2))
        self.assertEqual(jobs[0]['status'], 'review')
        self.assertEqual(jobs[1]['attempts'][0]['status'], 'skipped')

    def test_network_error_is_not_no_results(self):
        self.picture('ai-image', 'created')
        self.scene.update(media_need='image', public_queries=['box'], medium_reason='需要展示箱内结构')
        self.web.side_effect = OSError('offline')
        row = route(self.scene, 1, [])
        jobs = find([row], 2, False, None)
        self.assertEqual(jobs[0]['status'], 'retry')
        self.assertFalse(jobs[0]['make_now'])
        self.store('checks/online.json', jobs)
        with self.assertRaisesRegex(ValueError, '检索'):
            self.audit()
        self.web.side_effect = None
        jobs = find([row], 2, False, None)
        self.assertEqual(jobs[0]['status'], 'produce')
        self.store('checks/online.json', jobs)
        self.assertEqual(self.audit(), {'searched': 1})
        self.scene['public_queries'] = ['station']
        with self.assertRaisesRegex(ValueError, '检索'):
            self.audit()

    def test_a_query_or_a_local_generated_picture_is_not_a_search(self):
        self.picture('ai-image')
        self.scene.update(public_queries=['box'], demo=True)
        with self.assertRaisesRegex(ValueError, '检索'):
            self.audit()
        self.scene.update(reviewed_urls=['https://example.org/box'])
        with self.assertRaisesRegex(ValueError, 'medium_reason'):
            self.audit()
        self.scene.update(medium_reason='实拍只看到箱外，改画剖面')
        self.assertEqual(self.audit(), {'searched': 1})
        self.doc.update(allow_generation=False)
        with self.assertRaisesRegex(ValueError, '禁用生成'):
            self.audit()

    def test_source_link_and_demo_cannot_substitute_for_originals(self):
        for task in ('data', 'operation', 'illustration', 'evidence'):
            with self.subTest(task=task):
                self.scene.update(visual_task=task, demo=True, demo_reason='示范',
                                  source_ref='[来源](https://example.org/original)')
                self.assertEqual(route(self.scene, 1, [])['production']['mode'], 'primary')
                with self.assertRaisesRegex(ValueError, '原件'):
                    self.audit()
        self.scene['source_review'] = {'locator': '表1', 'reason': '列太宽'}
        with self.assertRaisesRegex(ValueError, '举证'):
            self.audit()

    def test_real_evidence_requires_original_and_basis(self):
        self.scene.update(visual_task='evidence', source_ref='资料第2栏')
        _, mat = self.picture('stock')
        with self.assertRaisesRegex(ValueError, '举证'):
            self.audit()
        mat.update(origin='record', basis='')
        with self.assertRaisesRegex(ValueError, '依据'):
            self.audit()
        mat.update(basis='资料第2栏')
        self.assertEqual(self.audit(), {'original': 1})
        mat.update(origin='capture', via='created')
        self.scene.update(visual_task='operation')
        self.assertEqual(self.audit(), {'original': 1})
        self.scene['media_need'] = 'video'
        with self.assertRaisesRegex(ValueError, '静图'):
            self.audit()

    def test_redrawing_real_data_and_hypothetical_math_are_distinct(self):
        self.scene.update(visual_task='data', demo=True)
        with self.assertRaisesRegex(ValueError, 'source_ref'):
            self.audit()
        self.scene['demo_reason'] = '假设四件里有一件发出'
        self.assertEqual(self.audit(), {'demo': 1})
        self.scene.update(source_ref='https://example.org/table', source_review={'reason': '表格太宽'})
        with self.assertRaisesRegex(ValueError, 'locator'):
            self.audit()
        self.scene['source_review']['locator'] = '表2第三列'
        self.assertEqual(self.audit(), {'redrawn': 1})

    def test_diagram_exemption_only_for_abstract_graphics(self):
        self.scene.update(visual_intent='mechanism', medium_reason='内部结构不可见')
        self.assertEqual(self.audit(), {'design': 1})
        self.scene.update(visual_intent='elapsed')
        with self.assertRaisesRegex(ValueError, '检索'):
            self.audit()

    def test_web_file_receipt_and_scope(self):
        image, mat = self.picture('stock', 'web')
        with self.assertRaisesRegex(ValueError, 'source.json'):
            self.audit()
        receipt = dict(sha256=hashlib.sha256(image.read_bytes()).hexdigest(), license='CC0',
                       artist='fixture', source_url='https://example.org/photo')
        self.store(image.name+'.source.json', receipt)
        self.assertEqual(self.audit(), {'covered': 1})
        self.scene.update(allow_web=False, web_reason='user')
        with self.assertRaisesRegex(ValueError, '禁用网络'):
            self.audit()
        self.scene.update(allow_web=True)
        from PIL import Image
        Image.new('RGB', (96, 54), 'green').save(image)
        with self.assertRaisesRegex(ValueError, '指纹'):
            self.audit()

    def test_primary_track_is_probed_and_cannot_skip_basis(self):
        track = self.root/'capture.mp4'
        subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-f', 'lavfi', '-i',
                        'testsrc2=size=96x54:duration=1', '-c:v', 'mpeg4', str(track)], check=True)
        self.doc['primary_source'] = track.name
        self.scene.update(visual_task='operation', media_need='video', visual_source=track.name,
                          source_ref='技能操作录屏')
        with self.assertRaisesRegex(ValueError, '实录'):
            self.audit()
        self.scene.update(basis='第 0 到 1 秒，按钮状态发生改变')
        self.assertEqual(self.audit(), {'original': 1})
        track.write_bytes(b'not a movie')
        with self.assertRaises(ValueError):
            self.audit()

    def test_webm_missing_stream_duration_uses_video_not_longer_audio(self):
        path = self.root/'clip.webm'
        subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-f', 'lavfi', '-i',
                        'testsrc2=size=160x90:rate=30:duration=2', '-f', 'lavfi', '-i',
                        'anullsrc=sample_rate=48000:duration=4', '-c:v', 'libvpx',
                        '-deadline', 'realtime', '-c:a', 'libopus', str(path)], check=True)
        meta = probe(path)
        self.assertGreater(meta['duration'], 3.9)
        self.assertAlmostEqual(meta['video_s'], 2, delta=.035)
        candidate = dict(id='clip', file=path.name, origin='stock', rights=True, privacy=True,
                         authentic=True, seen=True, action_verified=True, scores=[4]*5,
                         visible_change='测试图案逐帧移动')
        policy = dict(visual_intent='process', span_frames=30, fps=30)
        valid = rank([dict(candidate, trim=30)], 'illustration', policy, self.root)
        self.assertEqual(valid['pick'], 'clip', valid)
        invalid = rank([dict(candidate, trim=45)], 'illustration', policy, self.root)
        self.assertIsNone(invalid['pick'])
        self.assertIn('切片过短', invalid['ranked'][0]['issues'][0])
        self.scene.update(media_need='video', visual_source=path.name,
                          materials=[dict(path=path.name, via='local', origin='stock',
                                          source='测试信号', clip_in=1.5)])
        with self.assertRaisesRegex(ValueError, '视频不足'):
            self.audit()

    def test_rendition_has_one_extension_and_reuses_existing_edits(self):
        import web_visuals
        from types import SimpleNamespace
        from io import BytesIO
        clip = dict(height=54, width=96, src='https://upload.wikimedia.org/fixture.webm',
                    transcodekey='54p.vp9.webm', type='video/webm')
        source = dict(media_url=clip['src'], source_sha1='a'*40, id=123, kind='video',
                      width=192, height=108, duration=1, bytes=10)
        args = SimpleNamespace(id=123, max_height=54, dest=self.root, allow_attribution=False)
        data = BytesIO(b'test fixture')
        data.headers = {}
        with patch('web_visuals.pages', return_value=[dict(videoinfo=[dict(derivatives=[clip])])]), \
                patch('web_visuals.asset', side_effect=lambda *_: dict(source)), \
                patch('web_visuals.open_url', return_value=data) as request, \
                patch('web_visuals.subprocess.run'), \
                patch('web_visuals.subprocess.check_output', return_value=json.dumps(
                    dict(streams=[dict(height=54, width=96)], format=dict(duration=1)))):
            saved = web_visuals.fetch(args)
            path = Path(saved['path'])
            self.assertEqual(path.name, 'commons-123-aaaaaaaaaaaa-54p.vp9.webm')
            old = path.with_name(path.name + '.webm')
            path.rename(old)
            Path(saved['receipt']).rename(old.with_suffix('.webm.source.json'))
            self.assertEqual(web_visuals.fetch(args)['path'], str(old))
            self.assertEqual(request.call_count, 1)

    def test_director_insert_must_match_registered_bytes(self):
        from PIL import Image
        path, mat = self.picture("stock")
        folder = self.root/"public/assets"
        folder.mkdir(parents=True)
        target = folder/path.name
        path.rename(target)
        mat['path'] = self.scene['visual_source'] = "public/assets/image.png"
        self.scene.update(use_insert=True, candidates=[dict(id="photo", origin="stock",
                          file=mat['path'], rights=True, privacy=True, authentic=True, seen=True,
                          scores=[5]*5, why="测试画面")])
        plan = compile_plan(self.doc, 'script', 'explain', root=self.root)
        self.store(self.board, self.doc)
        self.assertEqual(verify(self.board, plan=plan)['records'], 1)
        Image.new('RGB', (96, 54), 'green').save(target)
        with self.assertRaisesRegex(ValueError, '文件已变化'):
            verify(self.board, plan=plan)

    def test_real_cli_accept_is_bound_to_frame_board_and_rechecks_files(self):
        image, _ = self.picture('record')
        self.scene.update(visual_task='evidence', source_ref='原件2', start_frame=0, end_frame_exclusive=30)
        for field in ('out_in', 'out_out'):
            del self.scene[field]
        self.store(self.board, self.doc)
        plan = self.cli('director.py', 'plan', self.board, '--mode', 'script', '--goal', 'trust')
        scan = dict(canReview=True, errors=[], sha256='fixture', planHash=plan_hash(plan),
                    screen=[], measure=dict(decodedFrames=30, LUFS=-14))
        choices = dict(sha256='fixture', reviewer='fixture', trials={}, unresolved=[])
        args = ['accept', self.store('scan.json', scan), self.root/'choices.json', '--plan',
                self.store('plan.json', plan)]
        for i, win in enumerate(plan['trials']):
            trial = dict(win, a='a'+str(i), b='b'+str(i), fps=30, visual={'changed': True})
            choices['trials'][win['role']] = dict(winner='a', why='测试原件可见')
            args += ['--trial', self.store(win['role']+'.json', trial)]
        for key in PASSES + TESTS:
            choices[key] = dict(frame=10, accepted=True, note='合成测试数据')
        self.store('choices.json', choices)
        self.assertTrue(self.cli('director.py', *args)['accepted'])
        self.assertFalse((self.root/'素材来源.json').exists())
        image.unlink()
        self.cli('director.py', *args, error='缺失')
        self.scene.update(visual_task='viewpoint', visual_source='diagram', materials=[])
        self.store(self.board, self.doc)
        self.cli('director.py', *args, error='分镜已变化')


if __name__ == '__main__':
    unittest.main(verbosity=2)
