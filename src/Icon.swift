import AppKit
let folder=URL(fileURLWithPath:CommandLine.arguments[1])
try FileManager.default.createDirectory(at:folder,withIntermediateDirectories:true)
for size in [16,32,128,256,512] {
    for scale in [1,2] {
        let n=size*scale
        let rep=NSBitmapImageRep(bitmapDataPlanes:nil,pixelsWide:n,pixelsHigh:n,bitsPerSample:8,samplesPerPixel:4,hasAlpha:true,isPlanar:false,colorSpaceName:.deviceRGB,bytesPerRow:0,bitsPerPixel:0)!
        NSGraphicsContext.saveGraphicsState()
        NSGraphicsContext.current=NSGraphicsContext(bitmapImageRep:rep)
        let ctx=NSGraphicsContext.current!.cgContext
        ctx.scaleBy(x:CGFloat(n)/1024,y:CGFloat(n)/1024)
        let box=NSBezierPath(roundedRect:NSRect(x:76,y:76,width:872,height:872),xRadius:205,yRadius:205)
        NSGradient(starting:NSColor(srgbRed:0.02,green:0.15,blue:0.22,alpha:1),ending:NSColor(srgbRed:0,green:0.58,blue:0.55,alpha:1))!.draw(in:box,angle:65)
        let eye=NSBezierPath()
        eye.move(to:NSPoint(x:162,y:512))
        eye.curve(to:NSPoint(x:862,y:512),controlPoint1:NSPoint(x:357,y:826),controlPoint2:NSPoint(x:667,y:826))
        eye.curve(to:NSPoint(x:162,y:512),controlPoint1:NSPoint(x:667,y:198),controlPoint2:NSPoint(x:357,y:198))
        eye.close()
        NSColor.white.setFill();eye.fill()
        NSColor(srgbRed:0,green:0.31,blue:0.34,alpha:1).setFill()
        NSBezierPath(ovalIn:NSRect(x:326,y:326,width:372,height:372)).fill()
        let play=NSBezierPath()
        play.move(to:NSPoint(x:460,y:410));play.line(to:NSPoint(x:622,y:512));play.line(to:NSPoint(x:460,y:614));play.close()
        NSColor(srgbRed:0.32,green:1,blue:0.81,alpha:1).setFill();play.fill()
        NSGraphicsContext.restoreGraphicsState()
        let name = "icon_\(size)x\(size)" + (scale==2 ? "@2x" : "") + ".png"
        try rep.representation(using:.png,properties:[:])!.write(to:folder.appendingPathComponent(name))
    }
}
