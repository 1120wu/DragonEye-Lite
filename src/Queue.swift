import SwiftUI
import AppKit

struct Row: Identifiable {
    let id = UUID()
    let path: String
    var error = ""
    var status = "等待"
    var detail = ""
    var folder = ""
    var progress = 0.0
}
struct Item: Decodable { let path, error: String }
struct Quality: Decodable, Identifiable {
    let id, label:String
    let bytes:Int
}
struct ShareInfo: Decodable {
    let title,audio:String
    let duration:Double
    let hasAudio,direct:Bool
    let audioBytes:Int
    let qualities:[Quality]
}
struct Reply: Decodable {
    var error: String?
    var result: String?
    var folder: String?
    var specs: ShareInfo?
    var items: [Item]?
    var progress: Double?
}
let root = Bundle.main.resourceURL!
let home = FileManager.default.homeDirectoryForCurrentUser
let outputs = home.appendingPathComponent("Movies/DragonEye Lite/out")
let litePython = home.appendingPathComponent("Library/Application Support/DragonEye Lite/venv/bin/python")

@MainActor func launch(job:String, source:String, sound:String, options:[String:String] = [:], progress:@escaping(Double)->Void,
                       finish:@escaping(Reply)->Void) -> Process? {
    let task = Process(), input = Pipe(), output = Pipe()
    task.executableURL = litePython
    task.environment = ["PATH":"/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin","HOME":home.path,"LANG":"en_US.UTF-8"]
    task.arguments = ["-E","-s","-B",root.appendingPathComponent("worker.py").path]
    task.standardInput = input
    task.standardOutput = output
    task.standardError = FileHandle.standardError
    do {
        let request = try JSONEncoder().encode(options.merging(["job":job,"source":source,"sound":sound]) { _,new in new })
        try task.run()
        DispatchQueue.global(qos:.userInitiated).async {
            let writer = input.fileHandleForWriting
            try? writer.write(contentsOf:request + Data([10]))
            try? writer.close()
            var buffer = Data()
            var last = Reply(error:"后台意外退出，请检查 Python 和 FFmpeg")
            let reader = output.fileHandleForReading
            while true {
                let part = reader.availableData
                if part.isEmpty { break }
                buffer.append(part)
                while let i = buffer.firstIndex(of:10) {
                    let line = buffer[..<i]
                    buffer.removeSubrange(...i)
                    guard let msg = try? JSONDecoder().decode(Reply.self,from:line) else {continue}
                    if let value = msg.progress {
                        DispatchQueue.main.async { progress(value) }
                    } else { last = msg }
                }
            }
            task.waitUntilExit()
            let reply = last
            DispatchQueue.main.async {finish(reply)}
        }
        return task
    } catch {
        DispatchQueue.main.async {finish(Reply(error:error.localizedDescription))}
        return nil
    }
}
@MainActor final class QueueModel: ObservableObject {
    @Published var rows = [Row]()
    @Published var busy = false
    @Published var stopping = false
    @Published var done = 0
    var process: Process?
    private var index = 0

    private var settings = [String:String]()
    func start(job: String, sound: String, options:[String:String] = [:]) {
        guard !busy else { return }
        settings = options
        busy = true; stopping = false; done = 0; process = nil; index = 0
        for i in rows.indices where rows[i].error.isEmpty {
            rows[i].status = "等待"; rows[i].detail = ""; rows[i].folder = ""; rows[i].progress = 0
        }
        if job == "join" {
            guard rows.count >= 2 else {busy = false; return}
            settings["others"] = String(decoding:try! JSONEncoder().encode(rows.dropFirst().map(\.path)),as:UTF8.self)
            for i in rows.indices {rows[i].status = "拼接中"}
        }
        advance(job, sound)
    }

    func cancel() {
        guard busy, !stopping else { return }
        stopping = true

        if let p = process, p.isRunning { p.terminate() }
    }

    private func advance(_ job: String, _ sound: String) {
        while index < rows.count && !rows[index].error.isEmpty { rows[index].status = "跳过"; index += 1; done += 1 }
        guard index < rows.count else { busy = false; process = nil; return }
        let i = index; rows[i].status = "执行中"
        process = launch(job:job,source:rows[i].path,sound:sound,options:settings,progress:{ [weak self] value in
            self?.rows[i].progress = value
        },finish:{ [weak self] reply in
            self?.finished(i,reply,job,sound)
        })
    }

    private func finished(_ i: Int, _ r: Reply, _ job: String, _ sound: String) {
        process = nil
        if stopping {
            for j in index..<rows.count where rows[j].error.isEmpty { rows[j].status = "已取消"; rows[j].progress = 0 }
            busy = false; stopping = false
            return
        }
        if let error = r.error, !error.isEmpty {
            rows[i].status = "失败"; rows[i].progress = 0
        } else {
            rows[i].status = "完成"; rows[i].folder = r.folder ?? ""; rows[i].progress = 1
        }
        rows[i].detail = r.error ?? r.result ?? ""
        if r.error == nil {
            History.shared.add(path:rows[i].path,job:job,folder:rows[i].folder)
        }
        if job=="join" {
            let first = rows[0]
            for j in rows.indices.dropFirst() {
                rows[j].status = first.status
                rows[j].detail = first.detail
                rows[j].folder = first.folder
            }
            done = rows.count; busy = false
            return
        }
        done += 1; index += 1; advance(job, sound)
    }
}


final class History: ObservableObject {
    static let shared = History()
    struct Entry: Codable, Identifiable {
        let id: UUID; var date: Date; var name: String; var job: String; var folder: String
    }
    private let key = "history.entries"
    @Published var entries: [Entry] = [] { didSet { save() } }
    private init() {
        if let data = UserDefaults.standard.data(forKey: key),
           let list = try? JSONDecoder().decode([Entry].self, from: data) { entries = list }
    }
    func add(path: String, job: String, folder: String) {
        let name = URL(fileURLWithPath: path).lastPathComponent
        entries = [Entry(id: UUID(), date: Date(), name: name, job: job, folder: folder)] + Array(entries.prefix(49))
    }
    func clear() { entries = [] }
    private func save() {
        UserDefaults.standard.set(try? JSONEncoder().encode(entries), forKey: key)
    }
}
