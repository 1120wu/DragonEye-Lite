import AppKit
let dir = URL(fileURLWithPath:CommandLine.arguments[1],isDirectory:true)
let lines = try JSONDecoder().decode([String].self,from:Data(contentsOf:dir.appendingPathComponent("lines.json")))
let width = Int(CommandLine.arguments[2])!
let height = Int(CommandLine.arguments[3])!
let rect = NSRect(x:0,y:0,width:width,height:height)
let style = NSMutableParagraphStyle()
style.alignment = .center
for (index,line) in lines.enumerated() {
    try autoreleasepool {
        let bitmap = NSBitmapImageRep(bitmapDataPlanes:nil,pixelsWide:width,pixelsHigh:height,bitsPerSample:8,samplesPerPixel:4,hasAlpha:true,isPlanar:false,colorSpaceName:.deviceRGB,bytesPerRow:0,bitsPerPixel:0)!
        NSGraphicsContext.saveGraphicsState()
        NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep:bitmap)
        defer {NSGraphicsContext.restoreGraphicsState()}
        NSColor.clear.setFill()
        rect.fill(using:.copy)
        if !line.isEmpty {
            var size = max(10,min(CGFloat(width)*0.061,CGFloat(height)*0.16))
            while true {
                let attributes:[NSAttributedString.Key:Any] = [.font:NSFont.boldSystemFont(ofSize:size),.foregroundColor:NSColor.white,.paragraphStyle:style]
                let string = NSAttributedString(string:line,attributes:attributes)
                let options:NSString.DrawingOptions = [.usesLineFragmentOrigin,.usesFontLeading]
                let bounds = string.boundingRect(with:NSSize(width:rect.width*0.92,height:10000),options:options)
                if bounds.height < rect.height*0.78 {
                    let box = NSRect(x:rect.width*0.04,y:rect.height*0.13,width:rect.width*0.92,height:ceil(bounds.height)+2)
                    NSColor.black.withAlphaComponent(0.65).setFill()
                    box.insetBy(dx:0,dy:-size*0.12).fill()
                    string.draw(with:box,options:options)
                    break
                }
                size -= 1
                if size<6 {throw NSError(domain:"字幕过长",code:1)}
            }
        }
        try bitmap.representation(using:.png,properties:[:])!.write(to:dir.appendingPathComponent("c\(index).png"))
    }
}
