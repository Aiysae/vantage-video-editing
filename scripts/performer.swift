// Vantage 3.0 / actor geometry. Read upright BGRA frames; output normalized top-left rectangles.
// No identity inference. Never alter or send footage. Use a new image request for each sample.
import Foundation
import CoreVideo
import Vision

struct Pose: Encodable {
    let face: [Double]?
    let hands: [[Double]]
    let people: Int
    let eyes: [[Double]]
    let aperture: Double?
    let yaw: Double?
    let roll: Double?
    let mouth: Double?
    let motion: Double?
    let frame: Int
}
func fail(_ s: String) -> Never {
    FileHandle.standardError.write(Data(("performer: " + s + "\n").utf8))
    exit(2)
}
let a = CommandLine.arguments
guard a.count == 5, let w = Int(a[1]), let h = Int(a[2]),
      let fps = Double(a[3]), let sample = Double(a[4]), w > 0, h > 0, fps > 0, sample > 0 else {
    fail("WIDTH HEIGHT FPS SAMPLE_HZ")
}
let row = w * 4
var buffer: CVPixelBuffer?
let status = CVPixelBufferCreate(kCFAllocatorDefault,w,h,kCVPixelFormatType_32BGRA,nil,&buffer)
guard status == kCVReturnSuccess, let pb = buffer else { fail("pixel buffer") }
let input = FileHandle.standardInput
let hand = VNDetectHumanHandPoseRequest()
hand.maximumHandCount = 2
let face = VNDetectFaceLandmarksRequest()
let encoder = JSONEncoder()
var n = 0
var last: [Double]?
func box(_ r: CGRect) -> [Double] {
    let x = min(1, max(0, Double(r.minX)))
    let y = min(1, max(0, 1 - Double(r.maxY)))
    return [x, y, max(0, min(Double(r.width),1-x)), max(0,min(Double(r.height),1-y))]
}
func detect(_ bytes: Data) throws {
    CVPixelBufferLockBaseAddress(pb,[])
    let dst = CVPixelBufferGetBaseAddress(pb)!
    let stride = CVPixelBufferGetBytesPerRow(pb)
    bytes.withUnsafeBytes { src in
        for i in 0..<h { memcpy(dst.advanced(by:i*stride), src.baseAddress!.advanced(by:i*row), row) }
    }
    CVPixelBufferUnlockBaseAddress(pb,[])
    let handler = VNImageRequestHandler(cvPixelBuffer:pb, orientation:.up,options:[:])
    try handler.perform([face,hand])
    let main = face.results?.max {
        $0.boundingBox.width * $0.boundingBox.height < $1.boundingBox.width * $1.boundingBox.height
    }
    let f = main.map { box($0.boundingBox) }
    var hands = [[Double]]()
    for obs in hand.results ?? [] {
        let pts = try obs.recognizedPoints(.all).values.filter { $0.confidence >= 0.36 }
        if pts.count < 4 { continue }
        let xs = pts.map { $0.location.x }, ys = pts.map { $0.location.y }
        let handRect = CGRect(x:xs.min()!, y:ys.min()!, width:xs.max()!-xs.min()!, height:ys.max()!-ys.min()!)
        let b = box(handRect.insetBy(dx:-0.02,dy:-0.04))
        if b[2] > 0 && b[3] > 0 { hands.append(b) }
    }
    var mouth:Double?, motion:Double?, aperture:Double?
    var eyes = [[Double]]()
    if let subject=main, let f=f {
        let groups=[subject.landmarks?.leftEye,subject.landmarks?.rightEye]
        var openness=[Double]()
        for group in groups {
            guard let pts=group?.normalizedPoints, pts.count>2 else { continue }
            let xs=pts.map { Double($0.x) }, ys=pts.map { Double($0.y) }
            let midx=(xs.min()!+xs.max()!)*0.5
            let midy=(ys.min()!+ys.max()!)*0.5
            let xx=min(1,max(0,f[0]+midx*f[2]))
            let yy=min(1,max(0,f[1]+(1-midy)*f[3]))
            eyes.append([xx,yy])
            let span=xs.max()!-xs.min()!
            if span>0.001 { openness.append((ys.max()!-ys.min()!)/span) }
        }
        if openness.count==2 {aperture=openness.reduce(0,+)/2}
    }
    if let points = main?.landmarks?.innerLips?.normalizedPoints, points.count > 2 {
        let ys = points.map { $0.y }
        mouth = Double(ys.max()!-ys.min()!)
    }
    if let prev = last, let curr = f {
        motion = zip(prev,curr).reduce(0.0) { $0 + abs($1.0 - $1.1) }
    }
    last = f
    let p = Pose(face:f,hands:hands,people:face.results?.count ?? 0,eyes:eyes,aperture:aperture,yaw:main?.yaw?.doubleValue,roll:main?.roll?.doubleValue,
                 mouth:mouth,motion:motion,frame:Int((Double(n)*fps/sample).rounded()))
    var line = try encoder.encode(p)
    line.append(10)
    FileHandle.standardOutput.write(line)
    n += 1
}
while true {
    let stop: Bool = autoreleasepool {
        var x = Data()
        while x.count < row*h {
            let d = input.readData(ofLength:row*h-x.count)
            if d.isEmpty {
                if x.isEmpty { return true }
                fail("short frame")
            }
            x.append(d)
        }
        do { try detect(x) } catch { fail(error.localizedDescription) }
        return false
    }
    if stop { break }
}
if n == 0 { fail("no frames") }
