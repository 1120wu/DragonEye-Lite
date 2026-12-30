import SwiftUI
import AppKit
import UniformTypeIdentifiers
struct Eye: View {
    @StateObject private var q = QueueModel()
    @State private var search = ""
    @State private var job = "info"
    @State private var audio = ""
    @State private var cache = false
    @State private var directory = ""
    @State private var other = [Row]()
    @State private var selected: UUID?
    @State private var scanning = false
    @State private var notice = ""
    @State private var link = ""
    @State private var showImport = false
    @State private var importing = false
    @State private var received = 0.0
    @State private var specs:ShareInfo?
    @State private var parsing=false
    @State private var parseTask:Process?
    @State private var parseID=UUID()
    @State private var parseError=""
    @State private var shareQuality=""
    @State private var target = "video"
    @State private var importedPath = ""
    func pasteShare() {
        link = NSPasteboard.general.string(forType:.string) ?? ""
        showImport = true
    }
    func download() {
        guard specs != nil else {return}
        let url = link.trimmingCharacters(in:.whitespacesAndNewlines)
        link = ""
        showImport = false
        importedPath = ""
        importing = true
        received = 0
        q.busy = true
        notice = ""
        q.process = launch(job:"download",source:url,sound:"",options:["target":target,"quality":(target=="mp3" || target=="wav") ? "" : shareQuality],progress:{received = $0},finish:{ reply in
            defer { q.process = nil; q.busy = false; q.stopping = false; importing = false }
            if let path = reply.result {
                importedPath = path
                History.shared.add(path:path,job:"download",folder:URL(fileURLWithPath:path).deletingLastPathComponent().path)
                let row = Row(path:path)
                q.rows.append(row)
                selected = row.id
                q.done = 0
            } else {
                notice = q.stopping ? "下载已取消" : (reply.error ?? "下载失败")
            }
        })
    }
    @State private var fromTime = "0"
    @State private var toTime = ""
    @State private var resolution = "720"
    @State private var quality = "26"
    @State private var speed = "2"
    @State private var volume = "1.5"
    @State private var angle = "90"
    @ViewBuilder
    var filterControls: some View {
        if job == "speed" {
            Picker("倍速", selection: $speed) {
                Text("0.5×").tag("0.5"); Text("1.5×").tag("1.5"); Text("2×").tag("2")
            }.pickerStyle(.segmented)
        } else if job == "volume" {
            Picker("音量百分比", selection: $volume) {
                Text("0%").tag("0"); Text("50%").tag("0.5")
                Text("150%").tag("1.5"); Text("200%").tag("2")
            }.pickerStyle(.segmented)
        } else if job == "rotate" {
            Picker("顺时针度数", selection: $angle) {
                Text("90°").tag("90"); Text("180°").tag("180"); Text("270°").tag("270")
            }.pickerStyle(.segmented)
        } else if job == "gif" {
            Text("前10秒 · 10fps")
                .font(.footnote)
                .foregroundStyle(.secondary)
        }
    }
    var settings:[String:String] {
        if job=="burn" {return ["subtitle":subtitle]}
        if let value = ["speed":speed,"volume":volume,"rotate":angle][job] {return ["value":value]}
        if job=="trim" {return ["start":fromTime,"end":toTime]}
        if job=="compress" {return ["resolution":resolution,"crf":quality]}
        return [:]
    }
    func appendFiles(_ urls:[URL]) -> Bool {
        guard !cache && !q.busy else {return false}
        var seen = Set(q.rows.map(\.path))
        let valid = urls.filter { $0.isFileURL && (try? $0.resourceValues(forKeys:[.isRegularFileKey]).isRegularFile)==true }
        for url in valid where seen.insert(url.path).inserted {q.rows.append(Row(path:url.path))}
        selected = selected ?? q.rows.first?.id
        q.done = 0
        notice = valid.isEmpty ? "请拖入媒体文件" : ""
        return !valid.isEmpty
    }
    struct PlayItem:Identifiable {let id = UUID(); let url:URL}
    @State private var playing:PlayItem?
    @State private var showHistory = false
    @State private var showAICache = false
    @ObservedObject private var history = History.shared
    @State private var subtitle = ""
    func move(_ step:Int) {
        guard let i = q.rows.firstIndex(where:{$0.id==selected}), q.rows.indices.contains(i+step) else {return}
        q.rows.swapAt(i,i+step)
    }
    let jobs = ["info","join","burn","trim","compress","speed","volume","rotate","gif","audio","video","frames","scenes","sub","merge","cache","mp4","mp3","smart","preview","transcribe","analyze"]
    let titles = ["媒体信息","视频拼接","烧录 SRT 字幕","按时间裁剪","压缩与分辨率","视频变速","调整视频音量","旋转视频","导出 GIF","提取 WAV","静音视频","每 5 秒抽帧","自动分镜 · 时间索引","导出字幕","合并音画","缓存配对 · 单组","转 MP4（H.264 / AAC）","导出 MP3","智能抽帧 · 时间索引","AI 预览图 · 最多 4 张","本地语音转文字","AI 视频分析 · 本地"]
    var current: Row? { q.rows.first { $0.id == selected } }
    func pick(_ sound: Bool = false) {
        let panel = NSOpenPanel()
        panel.canChooseDirectories = cache
        panel.canChooseFiles = !cache
        panel.allowsMultipleSelection = !cache && !sound
        guard panel.runModal() == .OK, let path = panel.url?.path else {return}
        if sound {audio = path; return}
        if !cache {
            _ = appendFiles(panel.urls)
            return
        }
        scan(path)
    }
    func scan(_ path:String) {
        scanning = true
        q.busy = true
        notice = ""
        q.process = launch(job:"scan",source:path,sound:"",progress:{_ in},finish:{ reply in
            defer {q.process = nil; q.busy = false; q.stopping = false; scanning = false}
            if q.stopping {notice = "扫描已取消"; return}
            guard let items = reply.items else {notice = reply.error ?? "扫描失败"; return}
            directory = path
            q.rows = items.map {Row(path:$0.path,error:$0.error,status:$0.error.isEmpty ? "待合并" : "跳过",detail:$0.error)}
            q.done = 0
            selected = q.rows.first?.id
            if items.isEmpty {notice = "未发现 video.m4s 或 audio.m4s"}
        })
    }
    private var hint:String {
        switch job {
        case "info":return "查看时长、分辨率、编码和音轨信息"
        case "join":return "统一画幅与音轨，依次拼接为 MP4"
        case "burn":return "把字幕永久写入画面，另存为 MP4"
        case "analyze":return "本地识别镜头、画面文字与对白"
        case "transcribe":return "本机识别语音，生成 TXT、SRT 和 JSON"
        case "compress":return "选择尺寸和画质，按比例压缩视频"
        case "preview":return "生成最多四张带时间戳的小图"
        default:return "按队列顺序处理，保留原始文件"
        }
    }
    var controls: some View {
        VStack(alignment:.leading,spacing:12) {
            HStack {
                VStack(alignment:.leading,spacing:4) {
                    Text(cache ? "缓存整理" : (titles[jobs.firstIndex(of:job) ?? 0])).font(.title2.bold())
                    Text(cache ? "扫描本地目录，预览配对后再合并" : hint).foregroundStyle(.secondary).font(.callout).lineLimit(2)
                }
                Spacer()
                Picker("",selection:$cache) {
                    Text("批量处理").tag(false)
                    Text("缓存整理").tag(true)
                }.pickerStyle(.segmented).frame(width:220)
                    .onChange(of:cache) { _, _ in
                        let old = q.rows
                        q.rows = other
                        other = old
                        selected = q.rows.first?.id
                        q.done = 0
                        notice = ""
                    }
            }
            HStack {
                if cache {
                    Button("选择缓存目录"){pick()}
                    Text(directory.isEmpty ? "递归查找同目录的 video.m4s 和 audio.m4s" : directory)
                        .lineLimit(1).truncationMode(.middle)
                    if !directory.isEmpty {Button("重新扫描"){scan(directory)}}
                } else {
                    Button {pick()} label: {Label("添加媒体",systemImage:"plus")}.keyboardShortcut("o")
                    Button {pasteShare()} label:{Label("粘贴分享",systemImage:"doc.on.clipboard")}
                        .keyboardShortcut("v",modifiers:[.command,.shift]).buttonStyle(.borderedProminent)
                        .help("从剪贴板粘贴 B 站分享文案或 HTTPS 直链")
                }
                Spacer()
                Button("移除"){q.rows.removeAll{$0.id == selected}; selected = nil; q.done = 0}.disabled(current == nil)
                Button("清空"){q.rows = []; selected = nil; q.done = 0; notice = ""; importedPath = ""; if cache {directory = ""}}.disabled(q.rows.isEmpty)
            }
            if !cache {filterControls}
            if !cache && job=="join" {
                HStack {
                    Button("上移"){move(-1)}.disabled(current==nil)
                    Button("下移"){move(1)}.disabled(current==nil)
                    Text("按队列顺序合成一个 MP4 · 至少两段").foregroundStyle(.secondary)
                }
            }
            if !cache && job=="burn" {
                HStack {
                    Button("选择 UTF-8 字幕") {
                        let panel = NSOpenPanel()
                        panel.allowedContentTypes = [.init(filenameExtension:"srt") ?? .plainText]
                        if panel.runModal() == .OK {subtitle = panel.url?.path ?? ""}
                    }
                    Text(subtitle.isEmpty ? "全队列共用一个 SRT 文件" : subtitle).lineLimit(1).truncationMode(.middle)
                }
            }
            if !cache && job == "trim" {
                HStack {
                    TextField("开始时间",text:$fromTime).frame(width:100)
                    Text("至")
                    TextField("留空到结尾",text:$toTime).frame(width:115)
                    Text("秒或 时:分:秒 · 应用于整个队列").foregroundStyle(.secondary)
                }
            }
            if !cache && job == "compress" {
                HStack {
                    Picker("尺寸上限",selection:$resolution) {
                        Text("原尺寸").tag("0")
                        ForEach(["1080","720","480"],id:\.self){ Text($0+"p").tag($0) }
                    }
                    Picker("画质",selection:$quality) {
                        Text("高画质").tag("21")
                        Text("均衡").tag("26")
                        Text("更小体积").tag("31")
                    }
                    Text("保持比例 · 不放大").foregroundStyle(.secondary)
                }
            }
            if !cache && job == "merge" {
                HStack {Button("选择共用音轨"){pick(true)}; Text(audio).lineLimit(1).truncationMode(.middle)}
            }
        }.disabled(q.busy)
    }
    func name(_ row:Row) -> String {
        if !cache {return URL(fileURLWithPath:row.path).lastPathComponent}
        let dir = URL(fileURLWithPath:row.path).deletingLastPathComponent().path
        return dir == directory ? "所选目录" : String(dir.dropFirst(directory.count+1))
    }
    var body: some View {
        HStack(spacing:0) {
            sidebar.disabled(q.busy)
            Divider()
            VStack(alignment:.leading,spacing:16){
            controls
            Divider()
            if !notice.isEmpty {
                HStack {Text(notice).foregroundStyle(.orange).lineLimit(3); Spacer()
                    Button("重新粘贴"){pasteShare()}.disabled(q.busy)
                }
            }
            if !cache && !importedPath.isEmpty {
                HStack {
                    Label("已保存 · "+URL(fileURLWithPath:importedPath).lastPathComponent,systemImage:"checkmark.circle.fill")
                        .foregroundStyle(.green).lineLimit(1).truncationMode(.middle)
                    Spacer()
                    Button("在访达中显示"){NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath:importedPath)])}
                    Button {importedPath=""} label: {Image(systemName:"xmark")}.buttonStyle(.plain)
                }
            }
            HStack {
                Text("队列 · \(q.rows.count) 项").bold()
                Spacer()
                if !q.rows.isEmpty {Text("完成 \(q.rows.filter{$0.status=="完成"}.count)   失败 \(q.rows.filter{$0.status=="失败"}.count)").foregroundStyle(.secondary).font(.callout)}
                if cache {Text("可尝试合并 \(q.rows.filter{$0.error.isEmpty}.count) 组 · 保留原文件")}
            }
            if q.rows.isEmpty {emptyQueue.frame(maxWidth:.infinity,maxHeight:.infinity)} else {
            List(q.rows,selection:$selected){row in
                HStack {
                    Image(systemName:cache ? "folder" : "play.rectangle").foregroundStyle(.teal)
                    Text(name(row)).lineLimit(1).truncationMode(.middle)
                    Spacer()
                    if row.progress > 0 && row.progress < 1 {
                        ProgressView(value:row.progress).frame(width:100)
                        Text("\(Int(row.progress*100))%").monospacedDigit()
                    }
                    Text(row.status).font(.callout.weight(.medium)).foregroundColor(row.status=="完成" ? .green : (row.error.isEmpty && row.status != "失败" ? .primary : .orange))
                }.padding(.vertical,8).tag(row.id)
            }.listStyle(.inset).clipShape(RoundedRectangle(cornerRadius:12))
            }
            if let row = current {
                HStack {
                    Text(row.path).lineLimit(1).truncationMode(.middle).textSelection(.enabled)
                    Spacer()
                    Button("预览原片"){playing=PlayItem(url:URL(fileURLWithPath:row.path))}
                    if !row.folder.isEmpty, let file = playable(row.folder) {
                        Button("播放结果"){playing=PlayItem(url:file)}
                    }
                    if !row.folder.isEmpty {Button("查看结果"){NSWorkspace.shared.open(URL(fileURLWithPath:row.folder))}}
                }
                if URL(fileURLWithPath:row.folder).lastPathComponent.hasPrefix("preview-") {
                    PreviewStrip(folder:row.folder)
                } else if !row.detail.isEmpty {
                    ScrollView {Text(readable(row.detail)).font(.callout).textSelection(.enabled).frame(maxWidth:.infinity,alignment:.leading)}.frame(height:102)
                }
            }
            HStack {
                Button("输出文件夹"){NSWorkspace.shared.open(outputs)}
                Spacer()
                if importing {
                    if received > 0 {ProgressView(value:received).frame(width:110)}
                    else {ProgressView().controlSize(.small)}
                    Text(received < 0.08 ? "正在解析…" : (received >= 0.9 ? "正在保存…" : "下载中 \(Int(received*100))%"))
                } else if scanning {ProgressView().controlSize(.small); Text("扫描中")}
                else if !q.rows.isEmpty {
                    ProgressView(value:Double(q.done),total:Double(q.rows.count)).frame(width:115)
                    Text("已处理 \(q.done)/\(q.rows.count)").monospacedDigit()
                }
                if q.busy {
                    Button(q.stopping ? "正在停止…" : "取消全部"){q.cancel()}.disabled(q.stopping).keyboardShortcut(.cancelAction)
                } else {
                    Button(cache ? "开始合并" : (job=="join" ? "开始拼接" : "开始处理")){q.start(job:cache ? "cache" : job,sound:audio,options:settings)}
                        .buttonStyle(.borderedProminent).controlSize(.large).keyboardShortcut(.defaultAction)
                        .disabled(!q.rows.contains{$0.error.isEmpty} || (!cache && ((job=="merge" && audio.isEmpty) || (job=="burn" && subtitle.isEmpty) || (job=="join" && q.rows.count<2))))
                }
            }
        }.padding(24).frame(minWidth:675,minHeight:550)
        }.frame(minWidth:900,idealWidth:1020,minHeight:600,idealHeight:700).tint(Color(red:0.02,green:0.52,blue:0.47))
         .dropDestination(for:URL.self) { urls,_ in appendFiles(urls) }
         .sheet(item:$playing){ item in ClipPlayer(url:item.url).frame(width:680,height:430) }
         .sheet(isPresented:$showAICache) { AICachePanel() }
         .sheet(isPresented:$showHistory) {
            VStack {
                HStack {
                    Text("最近完成 · 最多 50 条").font(.headline)
                    Spacer()
                    Button("清空记录"){history.clear()}.disabled(history.entries.isEmpty)
                    Button("关闭"){showHistory=false}.keyboardShortcut(.cancelAction)
                }
                List(history.entries){entry in
                    HStack {
                        VStack(alignment:.leading) {
                            Text(entry.name).lineLimit(1)
                            Text((jobs.firstIndex(of:entry.job).map{titles[$0]} ?? (entry.job=="download" ? "分享导入" : entry.job))+" · "+entry.date.formatted()).font(.caption)
                        }
                        Spacer()
                        if !entry.folder.isEmpty {
                            Button("打开结果"){NSWorkspace.shared.open(URL(fileURLWithPath:entry.folder))}
                                .disabled(!FileManager.default.fileExists(atPath:entry.folder))
                        }
                    }
                }.overlay {if history.entries.isEmpty {Text("暂无记录")}}
            }.padding().frame(width:540,height:380)
         }
         .sheet(isPresented:$showImport) {shareSheet.onDisappear {stopParsing(); link=""; specs=nil; parseError=""}}
         .onDisappear {if q.busy {q.cancel()}}
    }
}
private struct PreviewStrip: View {
    let folder: String
    struct Frame: Decodable { let file:String; let start:Double }
    var body: some View {
        let url = URL(fileURLWithPath:folder)
        if let bytes = try? Data(contentsOf:url.appendingPathComponent("index.json")),
           let frames = try? JSONDecoder().decode([Frame].self,from:bytes) {
            HStack {
                ForEach(frames.prefix(4),id:\.file) { f in
                    let file = url.appendingPathComponent(f.file)
                    if file.deletingLastPathComponent().standardizedFileURL.path == url.standardizedFileURL.path,
                       let image = NSImage(contentsOf:file) {
                        Button { NSWorkspace.shared.open(file) } label: {
                            VStack {
                                Image(nsImage:image).resizable().scaledToFit().frame(maxWidth:150,maxHeight:84)
                                Text(String(format:"%.2f 秒",f.start)).font(.caption).monospacedDigit()
                            }
                        }.buttonStyle(.plain)
                    }
                }
            }
        }
    }
}
@main struct DragonEye: App {
    init(){try? FileManager.default.createDirectory(at:outputs,withIntermediateDirectories:true); signal(SIGPIPE,SIG_IGN)}
    var body: some Scene {WindowGroup {
        if FileManager.default.isExecutableFile(atPath:litePython.path) { Eye() }
        else {
            ContentUnavailableView("请先配置 DragonEye Lite",systemImage:"shippingbox",
                description:Text("在解压目录运行 bash Setup.command，完成后重新打开应用。"))
                .frame(width:520,height:300)
        }
    }}
}

private func playable(_ folder:String)->URL? {
    let files = try? FileManager.default.contentsOfDirectory(at:URL(fileURLWithPath:folder),includingPropertiesForKeys:nil)
    return files?.first {["mp4","mov","m4v","mp3","wav","m4a"].contains($0.pathExtension.lowercased())}
}
import SwiftUI
import AVKit

struct ClipPlayer: View {
    @Environment(\.dismiss) private var dismiss
    @State private var player: AVPlayer
    @State private var failed = false
    init(url: URL) { _player = State(initialValue: AVPlayer(url: url)) }
    var body: some View {
        VideoPlayer(player: player)
            .onAppear { player.play() }
            .onReceive(player.publisher(for: \.status).receive(on:RunLoop.main)) { if $0 == .failed {failed = true} }
            .task { if let item = player.currentItem {
                for await status in item.publisher(for: \.status).values {
                    if status == .failed {failed = true; break}
                    if status == .readyToPlay {break}
                }
            } }
            .onDisappear { player.pause(); player.replaceCurrentItem(with: nil) }
            .onReceive(NotificationCenter.default.publisher(for: .AVPlayerItemFailedToPlayToEndTime)) { note in
                if (note.object as? AVPlayerItem) === player.currentItem { failed = true }
            }
            .overlay(alignment: .topTrailing) { Button("关闭") { dismiss() }.padding(10) }
            .alert("无法播放", isPresented: $failed) { Button("好") { dismiss() } } message: { Text("系统无法解码该视频。") }
    }
}
private func readable(_ raw:String) -> String {
    guard let obj = try? JSONSerialization.jsonObject(with:Data(raw.utf8)) as? [String:Any] else {return raw}
    var lines = [String]()
    if let fmt = obj["format"] as? [String:Any] {
        if let d = Double(fmt["duration"] as? String ?? "") {
            lines.append(String(format:"时长  %02d:%02d:%02d",Int(d)/3600,Int(d)/60%60,Int(d)%60))
        }
        if let bytes = Int64(fmt["size"] as? String ?? "") {
            lines.append("大小  "+ByteCountFormatter.string(fromByteCount:bytes,countStyle:.file))
        }
        for track in obj["streams"] as? [[String:Any]] ?? [] {
            let type = track["codec_type"] as? String ?? ""
            let kind = ["video":"视频","audio":"音频","subtitle":"字幕"][type] ?? type
            var line = kind+"  "+((track["codec_name"] as? String)?.uppercased() ?? "")
            if let w = track["width"], let h = track["height"] {line += "  ·  \(w) × \(h)"}
            if let rate = track["sample_rate"] {line += "  ·  \(rate) Hz"}
            lines.append(line)
        }
    }
    if let files = obj["files"] as? [String] {
        lines.append(files.count < 5 ? files.joined(separator:"   ·   ") : "已生成 \(files.count) 个文件")
    }
    if let shots = obj["shots"] as? [Any] {lines.append("检测到 \(shots.count) 个镜头")}
    if let segments = obj["segments"] as? [[String:Any]] {
        lines.append(segments.compactMap{$0["text"] as? String}.joined(separator:"\n"))
    }
    return lines.isEmpty ? raw : lines.joined(separator:"\n")
}

private extension Eye {
var sidebar: some View {
    struct Item: Identifiable { let id, name, icon: String }
    struct Category: Identifiable { let id: String; let items: [Item] }
    let groups: [Category] = [
        .init(id: "视频剪辑", items: [.init(id: "info", name: "媒体信息", icon: "info.circle"), .init(id: "join", name: "视频拼接", icon: "link"), .init(id: "merge", name: "合并音画", icon: "arrow.triangle.merge"),
            .init(id: "burn", name: "烧录字幕", icon: "flame"), .init(id: "trim", name: "按时间裁剪", icon: "scissors"), .init(id: "compress", name: "视频压缩", icon: "arrow.down.right.and.arrow.up.left"),
            .init(id: "speed", name: "播放速度", icon: "speedometer"), .init(id: "rotate", name: "旋转视频", icon: "rotate.right"), .init(id: "video", name: "移除音轨", icon: "video")]),
        .init(id: "音频", items: [.init(id: "volume", name: "音量", icon: "speaker.wave.2"), .init(id: "audio", name: "提取 WAV", icon: "waveform"), .init(id: "mp3", name: "导出 MP3", icon: "music.note")]),
        .init(id: "AI与字幕", items: [.init(id: "scenes", name: "自动分镜", icon: "rectangle.3.group"), .init(id: "sub", name: "导出字幕", icon: "captions.bubble"), .init(id: "smart", name: "智能抽帧", icon: "sparkles"),
            .init(id: "preview", name: "AI 预览图", icon: "play.rectangle"), .init(id: "transcribe", name: "语音转文字", icon: "text.bubble"), .init(id: "analyze", name: "视频分析", icon: "chart.bar")]),
        .init(id: "导出与工具", items: [.init(id: "gif", name: "导出 GIF", icon: "photo.on.rectangle"),
            .init(id: "frames", name: "定时抽帧", icon: "photo.stack"), .init(id: "cache", name: "缓存配对", icon: "internaldrive"), .init(id: "mp4", name: "转为 MP4", icon: "film")])
    ]
    return VStack(spacing: 0) {
        HStack(spacing: 9) { Image(nsImage:NSApp.applicationIconImage).resizable().frame(width:42,height:42)
            VStack(alignment:.leading) {Text("龙眸").font(.title2.bold()); Text("DragonEye Lite").font(.caption).foregroundStyle(.secondary)}; Spacer()
        }
        .frame(maxWidth: .infinity).padding(.horizontal,16).padding(.top, 14).padding(.bottom, 14)
        TextField("搜索工具",text:$search).textFieldStyle(.roundedBorder).padding(.horizontal,14).padding(.bottom,6)
        ScrollView {
            VStack(alignment: .leading, spacing: 12) {
                ForEach(groups.compactMap { g -> Category? in
                    let items = g.items.filter { search.isEmpty || $0.name.localizedCaseInsensitiveContains(search) || $0.id.localizedCaseInsensitiveContains(search) }
                    return items.isEmpty ? nil : Category(id:g.id,items:items)
                }) { group in
                    VStack(alignment: .leading, spacing: 3) {
                        Text(group.id).font(.caption.weight(.semibold)).foregroundStyle(.secondary).padding(.horizontal, 10)
                        ForEach(group.items) { item in
                            Button { if cache {cache=false}; job = item.id; notice="" } label: { Label(item.name, systemImage: item.icon)
                                .font(.system(size: 13, weight: !cache && job == item.id ? .semibold : .regular))
                                .foregroundStyle(!cache && job == item.id ? Color.teal : Color.primary)
                                .frame(maxWidth: .infinity, alignment: .leading)
                                .padding(.horizontal, 10).padding(.vertical, 7)
                                .background(RoundedRectangle(cornerRadius: 8, style: .continuous).fill(!cache && job == item.id ? Color.teal.opacity(0.15) : Color.clear))
                                .contentShape(Rectangle())
                            }.buttonStyle(.plain)
                        }
                    }
                }
            }
            .frame(maxWidth: .infinity, alignment: .leading).padding(.horizontal, 12).padding(.vertical, 10)
        }

        Divider()
        Button { showAICache = true } label: {
            Label("AI 缓存管理", systemImage: "internaldrive")
                .font(.system(size: 13, weight: .medium))
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(.horizontal, 22).padding(.top, 12).padding(.bottom, 4).contentShape(Rectangle())
        }.buttonStyle(.plain)
        Button { showHistory = true } label: {
            Label("历史记录", systemImage: "clock.arrow.circlepath")
                .font(.system(size: 13, weight: .medium))
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(.horizontal, 22).padding(.vertical, 12).contentShape(Rectangle())
        }.buttonStyle(.plain)
    }
    .frame(width: 205).frame(maxHeight: .infinity, alignment: .top).background(.regularMaterial)
}

var emptyQueue: some View {
    VStack(spacing: 12) {
        Image(systemName: cache ? "folder.badge.plus" : "square.and.arrow.down")
            .font(.system(size: 40, weight: .light))
            .foregroundStyle(.teal)
        Text(cache ? "选择缓存目录" : "拖入媒体文件")
            .font(.title3.weight(.semibold))
        Text(cache ? "选择缓存文件存放位置" : "拖放本地文件，或粘贴 B 站分享文案")
            .font(.callout)
            .foregroundStyle(.secondary)
        if scanning {
            ProgressView()
                .controlSize(.small)
                .tint(.teal)
        }
        if !cache {
            Button {pasteShare()} label: {Label("粘贴 B 站分享",systemImage:"link")}
                .controlSize(.large).buttonStyle(.borderedProminent).disabled(q.busy)
        }
        Button(cache ? "选择文件夹…" : "添加媒体…") { pick() }
            .buttonStyle(.borderedProminent)
            .tint(.teal)
            .disabled(q.busy)
    }
    .frame(maxWidth: .infinity, maxHeight: .infinity)
    .padding(32)
    .background { RoundedRectangle(cornerRadius: 16, style: .continuous).strokeBorder(.teal.opacity(0.7), style: StrokeStyle(lineWidth: 1.5, dash: [7, 5])).background(RoundedRectangle(cornerRadius: 16, style: .continuous).fill(.teal.opacity(0.06))) }
}

}

private extension Eye {
var shareSheet: some View {
    VStack(alignment:.leading,spacing:16) {
        HStack {
            Text(specs == nil ? "解析分享链接" : "选择下载内容").font(.title2.bold())
            Spacer()
            Text(specs == nil ? "1 / 2" : "2 / 2").foregroundStyle(.secondary)
        }
        if let info = specs {
            VStack(alignment:.leading,spacing:9) {
                Text(info.title).font(.headline).lineLimit(3).textSelection(.enabled)
                if !info.direct {
                    if info.duration>0 {
                        let seconds = Int(info.duration.rounded())
                        LabeledContent("时长",value:String(format:"%02d:%02d:%02d",seconds/3600,seconds/60%60,seconds%60))
                    }
                    LabeledContent("音轨",value:info.audio)
                } else {
                    Text("直链仅提供原文件，时长和轨道需下载后确认。").foregroundStyle(.secondary)
                }
            }.padding(14).frame(maxWidth:.infinity,alignment:.leading)
             .background(.teal.opacity(0.08),in:RoundedRectangle(cornerRadius:12))
            Picker("下载内容",selection:$target) {
                if info.hasAudio { Text(info.direct ? "原文件" : "视频＋声音").tag("video") }
                Text("仅视频（无声）").tag("silent")
                if info.hasAudio { Text("仅 MP3").tag("mp3"); Text("仅 WAV").tag("wav") }
            }.pickerStyle(.segmented)
            if target=="video" || target=="silent" {
                Picker("清晰度",selection:$shareQuality) {
                    ForEach(info.qualities) { item in Text(item.label).tag(item.id) }
                }.disabled(info.direct)
            } else {
                Text("优先获取独立音轨，保存为 "+target.uppercased()+"。").foregroundStyle(.secondary)
            }
            let bytes = estimate(info)
            if bytes>0 {
                LabeledContent("预计下载流量",value:ByteCountFormatter.string(fromByteCount:Int64(bytes),countStyle:.file))
                if bytes>1073741824 { Text("预计超过 1 GiB，请选择较低清晰度。").foregroundStyle(.orange) }
            }
            Text("保存到 影片 / DragonEye Lite / inbox · 仅下载有权使用的内容").font(.caption).foregroundStyle(.secondary)
            Divider()
            HStack {
                Button("更换链接"){specs=nil; parseError=""}
                Spacer()
                Button("不下载"){showImport=false}.keyboardShortcut(.cancelAction)
                Button("确认下载"){download()}.buttonStyle(.borderedProminent)
                    .disabled(shareQuality.isEmpty)
            }
        } else {
            Text("支持 B 站公开分享文案、b23.tv 和 HTTPS 直链。解析只查询规格，不保存媒体。")
                .font(.callout).foregroundStyle(.secondary)
            TextEditor(text:$link).frame(height:92).padding(6)
                .overlay(RoundedRectangle(cornerRadius:8).stroke(Color.secondary.opacity(0.4)))
                .disabled(parsing)
            if !parseError.isEmpty {Text(parseError).foregroundStyle(.orange).lineLimit(3)}
            HStack {
                Button("重新粘贴"){link=NSPasteboard.general.string(forType:.string) ?? ""; parseError=""}.disabled(parsing)
                Button("清空"){link="";parseError=""}.disabled(parsing)
                Spacer()
                if parsing {ProgressView().controlSize(.small)}
                Button("取消"){stopParsing();showImport=false}.keyboardShortcut(.cancelAction)
                Button(parsing ? "解析中…" : "解析视频"){inspectLink()}
                    .buttonStyle(.borderedProminent).keyboardShortcut(.defaultAction)
                    .disabled(parsing || link.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty)
            }
        }
    }.padding(22).frame(width:550)
}

func estimate(_ info:ShareInfo)->Int {
    let bytes=info.qualities.first{$0.id==shareQuality}?.bytes ?? 0
    if info.direct {return bytes}
    if target=="mp3" || target=="wav" {return info.audioBytes}
    return bytes == 0 ? 0 : bytes+(target=="video" ? info.audioBytes : 0)
}
func stopParsing() {
    parseID=UUID()
    if let p=parseTask,p.isRunning {p.terminate()}
    parseTask=nil
    parsing=false
}
func inspectLink() {
    guard !parsing else {return}
    parseError=""
    parsing=true
    let id=UUID()
    parseID=id
    parseTask=launch(job:"inspect",source:link,sound:"",progress:{_ in},finish:{reply in
        guard id==parseID else {return}
        parsing=false
        parseTask=nil
        guard let info=reply.specs,let first=info.qualities.first else {
            parseError=reply.error ?? "无法读取视频规格，请重试"
            return
        }
        shareQuality=first.id
        target=info.hasAudio ? "video" : "silent"
        specs=info
    })
}
}

private struct CacheReport: Decodable {
    let bytes: Int64
    let sessions: Int
    let released_bytes: Int64
}

private func cacheReport(_ action: String) -> CacheReport? {
    let task = Process(), output = Pipe()
    task.executableURL = litePython
    task.arguments = ["-I","-B",root.appendingPathComponent("ai_cache.py").path,action]
    task.environment = ["PATH":"/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin",
                        "HOME":FileManager.default.homeDirectoryForCurrentUser.path]
    task.standardOutput = output
    task.standardError = FileHandle.nullDevice
    do {
        try task.run()
        let data = output.fileHandleForReading.readDataToEndOfFile()
        task.waitUntilExit()
        guard task.terminationStatus == 0 else { return nil }
        return try JSONDecoder().decode(CacheReport.self, from: data)
    } catch { return nil }
}

private struct AICachePanel: View {
    @Environment(\.dismiss) var dismiss
    @State private var report: CacheReport?
    @State private var busy = false
    @State private var confirm = false
    @State private var notice = ""

    func refresh(_ clear: Bool = false) {
        guard !busy else { return }
        busy = true
        notice = ""
        DispatchQueue.global(qos:.userInitiated).async {
            let removed = clear ? cacheReport("clear") : nil
            let current = cacheReport("status")
            DispatchQueue.main.async {
                report = current
                busy = false
                if let removed {
                    notice = "已释放 " + ByteCountFormatter.string(fromByteCount: removed.released_bytes, countStyle:.file)
                } else if current == nil || clear {
                    notice = "缓存正在使用或暂时无法访问，请稍后刷新。"
                }
            }
        }
    }

    var body: some View {
        VStack(alignment:.leading,spacing:18) {
            HStack {
                Label("AI 缓存管理",systemImage:"internaldrive").font(.title2.bold())
                Spacer()
                Button("关闭"){dismiss()}.keyboardShortcut(.cancelAction)
            }
            HStack {
                VStack(alignment:.leading,spacing:6) {
                    Text(report.map { ByteCountFormatter.string(fromByteCount:$0.bytes,countStyle:.file) } ?? "—")
                        .font(.system(size:30,weight:.semibold)).monospacedDigit()
                    Text("观看记录 \(report?.sessions ?? 0) 项 · 临时片源、抽帧、文字和语音")
                        .foregroundStyle(.secondary)
                }
                Spacer()
                if busy { ProgressView().controlSize(.small) }
            }.padding(16).background(.teal.opacity(0.08),in:RoundedRectangle(cornerRadius:12))
            Text("读完末页仍可回看，AI 确认分析结束后清理。超过 24 小时未使用的新缓存，会在下次调用时清理。")
            Label("保留本地原片、主动下载的文件和导出成品",systemImage:"checkmark.shield").foregroundStyle(.teal)
            Divider()
            HStack {
                Text(notice).font(.caption).foregroundStyle(.secondary)
                Spacer()
                Button("刷新"){refresh()}.disabled(busy)
                Button("清理缓存…"){confirm=true}.disabled(busy || report == nil || (report?.bytes == 0 && report?.sessions == 0))
            }
        }.padding(24).frame(width:495).onAppear { refresh() }
        .alert("清理全部 AI 观看缓存？",isPresented:$confirm) {
            Button("取消",role:.cancel){}
            Button("清理",role:.destructive){refresh(true)}
        } message: {
            Text("包括旧版缓存。尚未读完的观看记录也会失效，需要重新抽帧。")
        }
    }
}
