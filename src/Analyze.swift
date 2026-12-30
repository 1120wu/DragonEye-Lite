import Foundation
import Vision

struct Label: Codable {
    let name:String
    let confidence:Float
}
struct Analysis: Codable {
    let labels:[Label]
    let text:[String]
}
func analyze(_ url:URL) throws -> Analysis {
    let classify = VNClassifyImageRequest()
    let ocr = VNRecognizeTextRequest()
    ocr.recognitionLevel = .accurate
    ocr.recognitionLanguages = ["zh-Hans","en-US"]
    ocr.usesLanguageCorrection = false
    try VNImageRequestHandler(url:url,options:[:]).perform([classify,ocr])
    let labels = (classify.results ?? []).filter{$0.confidence >= 0.25}
        .sorted{$0.confidence > $1.confidence}.prefix(5)
        .map{Label(name:$0.identifier,confidence:$0.confidence)}
    let words = (ocr.results ?? []).prefix(30).compactMap{$0.topCandidates(1).first?.string}
    return Analysis(labels:labels,text:words)
}
do {
    let items = try CommandLine.arguments.dropFirst().map { name in
        try autoreleasepool { try analyze(URL(fileURLWithPath:name)) }
    }
    FileHandle.standardOutput.write(try JSONEncoder().encode(items))
} catch {
    FileHandle.standardError.write(Data(error.localizedDescription.utf8))
    exit(1)
}
