import AVFoundation
import AppKit
let a=CommandLine.arguments,nf=a.count>4 ? Int(a[4])!:720,fps=a.count>5 ? Int32(a[5])!:24,dir=a[1],wav=URL(fileURLWithPath:a[2]),o=URL(fileURLWithPath:a[3])
try? FileManager.default.removeItem(at:o)
let w=try AVAssetWriter(outputURL:o,fileType:.mp4);w.shouldOptimizeForNetworkUse=true
let v=AVAssetWriterInput(mediaType:.video,outputSettings:[AVVideoCodecKey:AVVideoCodecType.h264,AVVideoWidthKey:1920,AVVideoHeightKey:1080,AVVideoColorPropertiesKey:[AVVideoColorPrimariesKey:AVVideoColorPrimaries_ITU_R_709_2,AVVideoTransferFunctionKey:AVVideoTransferFunction_ITU_R_709_2,AVVideoYCbCrMatrixKey:AVVideoYCbCrMatrix_ITU_R_709_2],AVVideoCompressionPropertiesKey:[AVVideoAverageBitRateKey:14_000_000,AVVideoProfileLevelKey:AVVideoProfileLevelH264HighAutoLevel]])
let ad=AVAssetWriterInputPixelBufferAdaptor(assetWriterInput:v,sourcePixelBufferAttributes:[kCVPixelBufferPixelFormatTypeKey as String:kCVPixelFormatType_32BGRA,kCVPixelBufferWidthKey as String:1920,kCVPixelBufferHeightKey as String:1080])
let au=AVAssetWriterInput(mediaType:.audio,outputSettings:[AVFormatIDKey:kAudioFormatMPEG4AAC,AVSampleRateKey:48000,AVNumberOfChannelsKey:2,AVEncoderBitRateKey:192000])
w.add(v);w.add(au)
let asset=AVURLAsset(url:wav),rd=try AVAssetReader(asset:asset),ro=AVAssetReaderTrackOutput(track:asset.tracks(withMediaType:.audio)[0],outputSettings:[AVFormatIDKey:kAudioFormatLinearPCM,AVLinearPCMBitDepthKey:16,AVLinearPCMIsFloatKey:false,AVLinearPCMIsBigEndianKey:false,AVLinearPCMIsNonInterleaved:false]);rd.add(ro);rd.startReading()
guard w.startWriting() else{fatalError("\(w.error!)")};w.startSession(atSourceTime:.zero)
let grp=DispatchGroup();grp.enter();grp.enter();var i=0
v.requestMediaDataWhenReady(on:DispatchQueue(label:"v")){while v.isReadyForMoreMediaData{if i==nf{v.markAsFinished();grp.leave();return}
autoreleasepool{let s=CGImageSourceCreateWithURL(URL(fileURLWithPath:String(format:"%@/f%04d.jpg",dir,i)) as CFURL,nil)!,im=CGImageSourceCreateImageAtIndex(s,0,nil)!
var pb:CVPixelBuffer?;CVPixelBufferPoolCreatePixelBuffer(nil,ad.pixelBufferPool!,&pb);CVPixelBufferLockBaseAddress(pb!,[]);let c=CGContext(data:CVPixelBufferGetBaseAddress(pb!),width:1920,height:1080,bitsPerComponent:8,bytesPerRow:CVPixelBufferGetBytesPerRow(pb!),space:im.colorSpace!,bitmapInfo:CGImageAlphaInfo.premultipliedFirst.rawValue|CGBitmapInfo.byteOrder32Little.rawValue)!;c.draw(im,in:CGRect(x:0,y:0,width:1920,height:1080));CVPixelBufferUnlockBaseAddress(pb!,[]);ad.append(pb!,withPresentationTime:CMTime(value:Int64(i),timescale:fps))};i+=1}}
au.requestMediaDataWhenReady(on:DispatchQueue(label:"a")){while au.isReadyForMoreMediaData{if let b=ro.copyNextSampleBuffer(){au.append(b)}else{au.markAsFinished();grp.leave();return}}}
grp.wait();let sm=DispatchSemaphore(value:0);w.finishWriting{sm.signal()};sm.wait();print(w.status == .completed ? "OK":"\(String(describing:w.error))")
