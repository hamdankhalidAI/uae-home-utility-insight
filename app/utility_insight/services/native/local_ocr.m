#import <Foundation/Foundation.h>
#import <Vision/Vision.h>
#import <AppKit/AppKit.h>
int main(int argc, char **argv) { @autoreleasepool {
 if(argc < 2) return 1; NSURL *url=[NSURL fileURLWithPath:[NSString stringWithUTF8String:argv[1]]]; NSImage *image=[[NSImage alloc] initWithContentsOfURL:url]; CGImageRef cg=[image CGImageForProposedRect:NULL context:nil hints:nil]; if (!cg) return 2;
 VNRecognizeTextRequest *req=[[VNRecognizeTextRequest alloc] init]; req.recognitionLevel=VNRequestTextRecognitionLevelAccurate; VNImageRequestHandler *handler=[[VNImageRequestHandler alloc] initWithCGImage:cg options:@{}]; NSError *error=nil; if (![handler performRequests:@[req] error:&error]) return 3; for (VNRecognizedTextObservation *obs in req.results) { VNRecognizedText *v=[[obs topCandidates:1] firstObject]; if(v) printf("%s\n",v.string.UTF8String); } return 0; }}
