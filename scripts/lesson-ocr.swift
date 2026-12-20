// Read one base64 PNG per line, matching the Windows worker protocol.
import Foundation
import Vision

while let line = readLine() {
    try autoreleasepool {
        guard let image = Data(base64Encoded: line) else { throw CocoaError(.fileReadCorruptFile) }
        let request = VNRecognizeTextRequest()
        request.recognitionLevel = .accurate
        request.recognitionLanguages = ["en-US"]
        request.usesLanguageCorrection = false
        try VNImageRequestHandler(data: image, options: [:]).perform([request])
        let words = (request.results ?? []).compactMap { $0.topCandidates(1).first?.string }
        let text = words.joined(separator: " ").components(separatedBy: .newlines).joined(separator: " ")
        FileHandle.standardOutput.write(Data((text + "\n").utf8))
    }
}
