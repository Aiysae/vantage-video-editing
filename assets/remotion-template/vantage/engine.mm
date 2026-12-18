// Vantage | macOS SDR compositor. Typed frame pipe -> Metal -> IOSurface -> hardware-only H.264.
#import <Foundation/Foundation.h>
#import <AVFoundation/AVFoundation.h>
#import <VideoToolbox/VideoToolbox.h>
#import <CoreVideo/CoreVideo.h>
#import <ImageIO/ImageIO.h>
#import <Metal/Metal.h>
#import <CoreGraphics/CoreGraphics.h>
#include <array>
#include <vector>
#include <cstdio>
#include <cmath>
#include <cstring>
#include <unistd.h>
#include <chrono>

static void need(bool ok, NSString *msg) {
    if (!ok) { fprintf(stderr,"Vantage: %s\n", msg.UTF8String ?: "native error"); exit(2); }
}
static NSString *str(const char *s) { return [NSString stringWithUTF8String:s]; }
static NSString *why(NSError *e, NSString *fallback) { return e.localizedDescription ?: fallback; }
static void readAll(void *p, size_t count) {
    if (count && fread(p,1,count,stdin)!=count) need(false,@"truncated or missing frame packet");
}
static NSDictionary *hwSpec() {
    return @{(__bridge NSString *)kVTVideoEncoderSpecification_RequireHardwareAcceleratedVideoEncoder:@YES};
}
// Passthrough writer starts with the actual encoder's format description, including SPS/PPS.
struct Output {
    AVAssetWriter *writer=nil;
    AVAssetWriterInput *input=nil;
    int timescale=0, frames=0;
};
static void receive(void *ctx,void *,OSStatus rc,VTEncodeInfoFlags flags,CMSampleBufferRef sample) {
 @autoreleasepool {
    need(rc==noErr && sample && !(flags & kVTEncodeInfo_FrameDropped),
         [NSString stringWithFormat:@"encoder failed/dropped a frame (%d)",rc]);
    Output &s=*static_cast<Output*>(ctx);
    @synchronized(s.writer){
     if(!s.input) {
        s.input=[AVAssetWriterInput assetWriterInputWithMediaType:AVMediaTypeVideo outputSettings:nil sourceFormatHint:CMSampleBufferGetFormatDescription(sample)];
        s.input.expectsMediaDataInRealTime=NO; s.input.mediaTimeScale=s.timescale;
        need([s.writer canAddInput:s.input],@"cannot add compressed video track");
        [s.writer addInput:s.input]; need([s.writer startWriting],why(s.writer.error,@"writer start failed"));
        [s.writer startSessionAtSourceTime:kCMTimeZero];
     }
     for(int i=0;!s.input.readyForMoreMediaData;i++){
        need(i<30000 && s.writer.status==AVAssetWriterStatusWriting,why(s.writer.error,@"encoder output stalled"));usleep(1000);
     }
     need([s.input appendSampleBuffer:sample],why(s.writer.error,@"cannot mux frame"));
     s.frames++;
    }
 }
}
static void setVT(VTCompressionSessionRef vt,CFStringRef name,id value){
    OSStatus rc=VTSessionSetProperty(vt,name,(__bridge CFTypeRef)value);
    need(rc==noErr,[NSString stringWithFormat:@"VT property %@ rejected (%d)",name,rc]);
}
static VTCompressionSessionRef createVT(int w,int h,double fps,int rate,Output *output) {
    VTCompressionSessionRef s=nullptr;
    NSDictionary *attrs=@{(NSString *)kCVPixelBufferPixelFormatTypeKey:@(kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange),(NSString *)kCVPixelBufferWidthKey:@(w),(NSString *)kCVPixelBufferHeightKey:@(h),(NSString *)kCVPixelBufferMetalCompatibilityKey:@YES,(NSString *)kCVPixelBufferIOSurfacePropertiesKey:@{}};
    OSStatus rc=VTCompressionSessionCreate(nullptr,w,h,kCMVideoCodecType_H264,(__bridge CFDictionaryRef)hwSpec(),(__bridge CFDictionaryRef)attrs,nullptr,receive,output,&s);
    need(rc==noErr && s,[NSString stringWithFormat:@"no hardware H.264 encoder (%d)",rc]);
    setVT(s,kVTCompressionPropertyKey_RealTime,@NO);
    setVT(s,kVTCompressionPropertyKey_ProfileLevel,(__bridge id)kVTProfileLevel_H264_High_AutoLevel);
    setVT(s,kVTCompressionPropertyKey_AllowFrameReordering,@YES);
    setVT(s,kVTCompressionPropertyKey_ExpectedFrameRate,@(fps));
    setVT(s,kVTCompressionPropertyKey_MaxKeyFrameInterval,@(int(round(fps*2))));
    setVT(s,kVTCompressionPropertyKey_ColorPrimaries,(__bridge id)kCMFormatDescriptionColorPrimaries_ITU_R_709_2);
    setVT(s,kVTCompressionPropertyKey_TransferFunction,(__bridge id)kCMFormatDescriptionTransferFunction_ITU_R_709_2);
    setVT(s,kVTCompressionPropertyKey_YCbCrMatrix,(__bridge id)kCMFormatDescriptionYCbCrMatrix_ITU_R_709_2);
    if(rate<0) setVT(s,kVTCompressionPropertyKey_Quality,@(-double(rate)/10000.0));
    else setVT(s,kVTCompressionPropertyKey_AverageBitRate,@(rate));
    rc=VTCompressionSessionPrepareToEncodeFrames(s);
    CFTypeRef value=nullptr;
    OSStatus get=VTSessionCopyProperty(s,kVTCompressionPropertyKey_UsingHardwareAcceleratedVideoEncoder,nullptr,&value);
    bool yes=rc==noErr && get==noErr && value && CFEqual(value,kCFBooleanTrue);
    if(value)CFRelease(value);
    need(yes,@"VideoToolbox did not confirm hardware compression on the selected session");
    return s;
}
static void releaseVT(VTCompressionSessionRef s){VTCompressionSessionInvalidate(s);CFRelease(s);}
static id<MTLComputePipelineState> kernel(id<MTLDevice> dev,id<MTLLibrary> lib,NSString *name) {
    id<MTLFunction> fn=[lib newFunctionWithName:name];
    need(fn!=nil,@"missing Metal kernel"); NSError *err=nil;
    id<MTLComputePipelineState> state=[dev newComputePipelineStateWithFunction:fn error:&err];
    need(state!=nil,why(err,@"pipeline creation failed"));return state;
}
static id<MTLTexture> texture(id<MTLDevice> dev,int width,int height, bool output) {
    MTLTextureDescriptor *d=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm width:width height:height mipmapped:NO];
    d.storageMode=MTLStorageModeShared;
    d.usage=output?(MTLTextureUsageShaderWrite|MTLTextureUsageShaderRead):MTLTextureUsageShaderRead;
    id<MTLTexture> t=[dev newTextureWithDescriptor:d]; need(t!=nil,@"cannot allocate texture");return t;
}
struct Frame {
    uint32_t h[4]={}; // bytes, source frame, cue count, capture kind
    std::array<float,20*24> cues;
    std::vector<unsigned char> bytes;
    std::vector<unsigned char> pixels;
    id<MTLTexture> src=nil, dst=nil;
    id<MTLCommandBuffer> cmd=nil;
    CVPixelBufferRef pb=nullptr;
    CVMetalTextureRef y=nullptr,uv=nullptr;
    void decode(int w,int hgt) {
        if(h[3]&2){ // raw BGRA from a local media decoder
            need(bytes.size()==size_t(w)*hgt*4,@"expected BGRA frame");pixels.swap(bytes);return;
        }
        CFDataRef d=CFDataCreateWithBytesNoCopy(kCFAllocatorDefault,bytes.data(),(CFIndex)bytes.size(),kCFAllocatorNull);
        CGImageSourceRef source=CGImageSourceCreateWithData(d,nullptr);
        need(source && CGImageSourceGetCount(source)==1,@"invalid captured image");
        CGImageRef im=CGImageSourceCreateImageAtIndex(source,0,nullptr);
        need(im && CGImageGetWidth(im)==size_t(w) && CGImageGetHeight(im)==size_t(hgt),@"frame dimensions mismatch");
        pixels.resize((size_t)w*hgt*4);
        CGColorSpaceRef cs=CGColorSpaceCreateDeviceRGB();
        CGContextRef ctx=CGBitmapContextCreate(pixels.data(),w,hgt,8,w*4,cs,(CGBitmapInfo)kCGImageAlphaPremultipliedFirst | (CGBitmapInfo)kCGBitmapByteOrder32Little);
        need(ctx!=nullptr,@"cannot create bitmap");
        CGContextSetBlendMode(ctx,kCGBlendModeCopy);
        CGContextDrawImage(ctx,CGRectMake(0,0,w,hgt),im);
        CGContextRelease(ctx); CGColorSpaceRelease(cs); CGImageRelease(im); CFRelease(source);CFRelease(d);
    }
    void releaseFrame() {
        if(y)CFRelease(y);if(uv)CFRelease(uv);if(pb)CVPixelBufferRelease(pb);
        y=nullptr;uv=nullptr;pb=nullptr;cmd=nil;
    }
};
static void dispatchPixels(id<MTLComputeCommandEncoder> enc,NSUInteger w,NSUInteger h) {
    [enc dispatchThreadgroups:MTLSizeMake((w+15)/16,(h+15)/16,1) threadsPerThreadgroup:MTLSizeMake(16,16,1)];
    [enc endEncoding];
}
static void saveFrame(NSString *dir,uint32_t idx,id<MTLTexture> t,int w,int h) {
    NSMutableData *d=[NSMutableData dataWithLength:(NSUInteger)w*h*4];
    [t getBytes:d.mutableBytes bytesPerRow:w*4 fromRegion:MTLRegionMake2D(0,0,w,h) mipmapLevel:0];
    NSString *f=[dir stringByAppendingPathComponent:[NSString stringWithFormat:@"%08u.bgra",idx]];
    need([d writeToFile:f options:NSDataWritingWithoutOverwriting error:nil],@"cannot save QA frame");
}
int main(int argc,char **argv) {
 @autoreleasepool {
    need(argc==3 || argc==12,@"usage: engine shader.metal probe | encode width height fpsNum fpsDen first length bitrate out.mp4 refDir");
    id<MTLDevice> dev=MTLCreateSystemDefaultDevice();need(dev!=nil,@"no Metal device");
    NSError *err=nil;
    NSString *src=[NSString stringWithContentsOfFile:str(argv[1]) encoding:NSUTF8StringEncoding error:&err];
    need(src!=nil,why(err,@"no shader source"));
    id<MTLLibrary> lib=[dev newLibraryWithSource:src options:nil error:&err];
    need(lib!=nil,why(err,@"shader compile failed"));
    id<MTLComputePipelineState> fx=kernel(dev,lib,@"finishFrame"),pack=kernel(dev,lib,@"convert420");
    id<MTLCommandQueue> queue=[dev newCommandQueue]; need(queue!=nil,@"no Metal command queue");
    if(argc==3){Output dummy;releaseVT(createVT(1280,720,30,4000000,&dummy));}
    if(argc==3)fprintf(stdout,"Metal=%s pipelines=finishFrame,convert420 VideoToolbox=h264 hardware=true required=true\n",dev.name.UTF8String);
    fflush(stdout);
    if(argc==3){need(!strcmp(argv[2],"probe"),@"expected probe");return 0;}
    need(!strcmp(argv[2],"encode"),@"expected encode");
    int w=atoi(argv[3]),h=atoi(argv[4]),fpsN=atoi(argv[5]),fpsD=atoi(argv[6]);
    int first=atoi(argv[7]),length=atoi(argv[8]),rate=atoi(argv[9]);
    need(w>=16 && h>=16 && w<=8192 && h<=8192 && !(w%2+h%2) && fpsN>0 && fpsD>0 && length>0 && first>=0 && rate!=0 && rate>=-10000,@"invalid video spec");
    NSString *target=str(argv[10]),*refs=str(argv[11]);
    AVAssetWriter *writer=[[AVAssetWriter alloc] initWithURL:[NSURL fileURLWithPath:target] fileType:AVFileTypeMPEG4 error:&err];
    need(writer!=nil,why(err,@"cannot create writer"));
    Output sink; sink.writer=writer;sink.timescale=fpsN;writer.shouldOptimizeForNetworkUse=NO;
    VTCompressionSessionRef codec=createVT(w,h,double(fpsN)/fpsD,rate,&sink);
    CVPixelBufferPoolRef pool=VTCompressionSessionGetPixelBufferPool(codec);
    need(pool!=nullptr,@"no Metal-compatible pixel buffer pool");
    fprintf(stdout,"Metal=%s VideoToolbox=h264 hardware=true required=true mode=%s target=%.4f\n",dev.name.UTF8String,rate<0?"quality":"bps",rate<0?-double(rate)/10000.:rate);
    fflush(stdout);
    CVMetalTextureCacheRef cache=nullptr;
    need(CVMetalTextureCacheCreate(nullptr,nullptr,dev,nullptr,&cache)==kCVReturnSuccess,@"Metal texture cache failed");
    int batch=(w*h>4096*2160)?1:((w*h>1920*1080)?2:4);
    std::vector<Frame> frames(batch); Frame *slots=frames.data();
    for(Frame &s:frames){s.src=texture(dev,w,h,false);s.dst=texture(dev,w,h,true);}
    double ms=0;int processed=0;long long effects=0;
    for(int offset=0;offset<length;offset+=batch) @autoreleasepool {
      int count=std::min(batch,length-offset);
      for(int j=0;j<count;j++){
        Frame &f=slots[j];readAll(f.h,16);
        need(f.h[1]==uint32_t(first+offset+j) && f.h[2]<=24 && f.h[0]>0 && f.h[0]<=size_t(w)*h*6+1048576,@"invalid packet header or frame order");
        readAll(f.cues.data(),f.h[2]*80); f.bytes.resize(f.h[0]);readAll(f.bytes.data(),f.h[0]);
      }
      dispatch_apply(count,dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0),^(size_t i){@autoreleasepool{slots[i].decode(w,h);}});
      for(int j=0;j<count;j++){
        Frame &f=slots[j];
        need(CVPixelBufferPoolCreatePixelBuffer(nullptr,pool,&f.pb)==kCVReturnSuccess,@"no IOSurface pixel buffer");
        CVBufferSetAttachment(f.pb,kCVImageBufferColorPrimariesKey,kCVImageBufferColorPrimaries_ITU_R_709_2,kCVAttachmentMode_ShouldPropagate);
        CVBufferSetAttachment(f.pb,kCVImageBufferTransferFunctionKey,kCVImageBufferTransferFunction_ITU_R_709_2,kCVAttachmentMode_ShouldPropagate);
        CVBufferSetAttachment(f.pb,kCVImageBufferYCbCrMatrixKey,kCVImageBufferYCbCrMatrix_ITU_R_709_2,kCVAttachmentMode_ShouldPropagate);
        need(CVMetalTextureCacheCreateTextureFromImage(nullptr,cache,f.pb,nullptr,MTLPixelFormatR8Unorm,w,h,0,&f.y)==0 && CVMetalTextureCacheCreateTextureFromImage(nullptr,cache,f.pb,nullptr,MTLPixelFormatRG8Unorm,w/2,h/2,1,&f.uv)==0,@"no NV12 Metal planes");
        [f.src replaceRegion:MTLRegionMake2D(0,0,w,h) mipmapLevel:0 withBytes:f.pixels.data() bytesPerRow:w*4];
        f.cmd=[queue commandBuffer];f.cmd.label=@"Vantage · optical pass + 709";
        if(f.h[2]){
          ++processed;effects+=f.h[2];
          id<MTLComputeCommandEncoder> e=[f.cmd computeCommandEncoder];
          [e setComputePipelineState:fx]; [e setTexture:f.src atIndex:0]; [e setTexture:f.dst atIndex:1];
          [e setBytes:f.cues.data() length:f.h[2]*80 atIndex:0]; [e setBytes:&f.h[2] length:4 atIndex:1];
          dispatchPixels(e,w,h);
        }
        id<MTLComputeCommandEncoder> p=[f.cmd computeCommandEncoder];[p setComputePipelineState:pack];
        [p setTexture:f.h[2]?f.dst:f.src atIndex:0];
        [p setTexture:CVMetalTextureGetTexture(f.y) atIndex:1]; [p setTexture:CVMetalTextureGetTexture(f.uv) atIndex:2];
        dispatchPixels(p,w/2,h/2);[f.cmd commit];
      }
      for(int j=0;j<count;j++){
        Frame &f=slots[j];[f.cmd waitUntilCompleted]; need(f.cmd.status==MTLCommandBufferStatusCompleted,why(f.cmd.error,@"GPU execution failed"));
        ms+=1000.*(f.cmd.GPUEndTime-f.cmd.GPUStartTime);
        if(f.h[3]&1)saveFrame(refs,f.h[1],f.h[2]?f.dst:f.src,w,h);
        VTEncodeInfoFlags flags=0;
        OSStatus rc=VTCompressionSessionEncodeFrame(codec,f.pb,CMTimeMake(int64_t(offset+j)*fpsD,fpsN),CMTimeMake(fpsD,fpsN),nullptr,nullptr,&flags);
        need(rc==noErr && !(flags & kVTEncodeInfo_FrameDropped),[NSString stringWithFormat:@"cannot submit frame %d (%d)",offset+j,rc]);
        f.releaseFrame();
      }
    }
    need(VTCompressionSessionCompleteFrames(codec,kCMTimeInvalid)==noErr,@"hardware flush failed");
    releaseVT(codec);
    need(sink.input && sink.frames==length,@"hardware frame count mismatch");
    [sink.input markAsFinished];[writer endSessionAtSourceTime:CMTimeMake(int64_t(length)*fpsD,fpsN)];
    dispatch_semaphore_t done=dispatch_semaphore_create(0);
    [writer finishWritingWithCompletionHandler:^{dispatch_semaphore_signal(done);}];
    need(dispatch_semaphore_wait(done,dispatch_time(DISPATCH_TIME_NOW,120*NSEC_PER_SEC))==0,@"encoder finish timeout");
    need(writer.status==AVAssetWriterStatusCompleted,why(writer.error,@"writer failed"));
    CFRelease(cache);
    fprintf(stdout,"frames=%d fxFrames=%d cuePasses=%lld metal420=%d gpuMs=%.3f encoder=H264-VT-hardware-only\n",length,processed,effects,length,ms);
    return 0;
 }
}
