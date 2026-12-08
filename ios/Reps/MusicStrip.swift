import SwiftUI

/// The music: the song, and previous, back, play or pause, forward
/// and next. Dark in both themes, as Spotify asks of what stands behind its artwork.
///
/// With music on this phone (Settings → Music), the buttons go straight to the Spotify app and
/// the song is what it says (SpotifyRemote): at once, and Play wakes Spotify with the playlist
/// wanted. Elsewhere, homehub does what is asked; the strip shows it at once and checks soon.
/// homehub is asked every 1.5 s either way: it moves a workout's music on, stage by stage.
struct MusicStrip: View {
    @Environment(AppModel.self) private var model
    @State private var music: MusicState?
    @State private var heard = Date.now
    @State private var woken = false  // Spotify here, woken once as the workout opens
    @Environment(\.playerScale) private var scale

    private var remote: SpotifyRemote { model.spotify }
    private var direct: Bool { remote.onPhone && remote.connected }

    var body: some View {
        // A VStack, not a Group: a Group passes .task to what is inside it, and before the
        // first answer nothing is, so it would never ask.
        VStack(spacing: 0) {
            if let music, music.linked {
                VStack(spacing: 2) {
                    HStack(spacing: 10) {
                        // Always the artwork's room, so the strip never shifts as it loads.
                        let art = music.song?.art ?? ""
                        let shown = !direct || remote.song?.title == music.song?.title
                        AsyncImage(url: shown && !art.isEmpty ? URL(string: art) : nil) { image in
                            image.resizable()
                        } placeholder: {
                            Color.white.opacity(0.08)
                        }
                        .frame(width: 36 * scale, height: 36 * scale).clipShape(RoundedRectangle(cornerRadius: 4))
                        VStack(alignment: .leading, spacing: 0) {
                            Text(title(music)).font(.ember(0.95 * scale, 700)).lineLimit(1)
                            Text(under(music)).font(.ember(0.83 * scale))
                                .foregroundStyle(Color(hex: 0xC9C9C9)).lineLimit(1)
                        }
                        Spacer(minLength: 0)
                        SpotifyLogo(side: 24 * scale)  // at the right, clear of the artwork
                    }
                    HStack(spacing: 0) {
                        control("backward.end.fill", "previous")
                        control("gobackward.15", "back")
                        control(playing(music) ? "pause.fill" : "play.fill", "toggle")
                        control("goforward.15", "forward")
                        control("forward.end.fill", "next")
                    }
                    progress(music)
                }
                .foregroundStyle(.white)
                .padding(.horizontal, 12).padding(.top, 8).padding(.bottom, 6)
                .background(Color(hex: 0x191414), in: RoundedRectangle(cornerRadius: 18))
            }
        }
        .task {
            while !Task.isCancelled {
                await fetch()
                try? await Task.sleep(for: .milliseconds(1500))
            }
        }
    }

    private func fetch() async {
        if let fresh: MusicState = try? await API.live.get("/api/music", token: model.token) {
            music = fresh
            heard = .now
            remote.configure(clientID: fresh.clientId ?? "")
            wake(fresh)
        }
    }

    /// The workout has opened (the strip is only in the player): with music on this phone and
    /// nothing playing, wake Spotify here with the playlist wanted, once: homehub can't
    /// start it while Spotify sleeps.
    private func wake(_ music: MusicState) {
        guard !woken, remote.onPhone, !remote.connected, music.song?.playing != true,
              let wanted = music.wanted else { return }
        woken = true
        remote.play(wanted.uri)
    }

    private func title(_ music: MusicState) -> String {
        if direct, let song = remote.song { return song.title }
        return music.song?.title ?? music.mix?.name ?? "Music"
    }

    private func under(_ music: MusicState) -> String {
        if remote.onPhone, let problem = remote.problem { return problem }
        if direct, let song = remote.song { return song.by }
        if remote.onPhone && music.song == nil { return "Press play: Spotify opens on this phone" }
        return music.note.isEmpty ? (music.song?.by ?? "Press play") : music.note
    }

    private func playing(_ music: MusicState) -> Bool {
        direct ? remote.song?.playing == true : music.song?.playing == true
    }

    private func control(_ symbol: String, _ action: String) -> some View {
        Button { press(action) } label: {
            Image(systemName: symbol).font(.system(size: 20 * scale, weight: .semibold))
                .frame(maxWidth: .infinity, minHeight: 40 * scale)
        }
        .buttonStyle(.plain)
    }

    private func press(_ action: String) {
        if direct {
            switch action {
            case "toggle": remote.toggle()
            case "next": remote.next()
            case "previous": remote.previous()
            case "back": remote.seek(by: -15)
            default: remote.seek(by: 15)
            }
            return
        }
        if remote.onPhone && action == "toggle" && music?.song?.playing != true {
            remote.play(music?.wanted?.uri ?? "")  // wakes Spotify here, with the mix
            return
        }
        if action == "toggle", let shown = music {  // shown at once; homehub follows
            music = shown.toggled
            heard = .now
        }
        Task {
            if let fresh: MusicState = try? await API.live.post(
                "/api/music", MusicAction(action: action), token: model.token) {
                music = fresh
                heard = .now
            }
            try? await Task.sleep(for: .milliseconds(400))  // Spotify catches up: look again
            await fetch()
        }
    }

    /// How far into the song: moved on between readings while it plays.
    private func progress(_ music: MusicState) -> some View {
        TimelineView(.periodic(from: .now, by: 0.5)) { time in
            let length: Double
            let at: Double
            if direct, let song = remote.song {
                (length, at) = (song.length, song.now)
            } else {
                let song = music.song
                length = song?.length ?? 0
                at = (song?.at ?? 0) + (song?.playing == true
                                        ? time.date.timeIntervalSince(heard) : 0)
            }
            return GeometryReader { box in
                ZStack(alignment: .leading) {
                    Capsule().fill(.white.opacity(0.18))
                    Capsule().fill(.white)
                        .frame(width: length > 0 ? box.size.width * min(1, at / length) : 0)
                }
            }
            .frame(height: 2)
            .opacity(length > 0 ? 1 : 0)
        }
    }
}

nonisolated struct MusicState: Decodable {
    let linked: Bool
    let song: Song?
    let note: String
    let mix: Mix?
    let clientId: String?  // reps's Spotify app ID (public), to control Spotify here
    let wanted: Wanted?  // the playlist homehub wants now: what Spotify here wakes with

    /// The same, with play and pause swapped: shown before homehub says so.
    var toggled: MusicState {
        MusicState(linked: linked, song: song?.toggled, note: note, mix: mix, clientId: clientId,
                   wanted: wanted)
    }
}

nonisolated struct Song: Decodable {
    let title: String
    let by: String
    let art: String
    let playing: Bool
    let length: Double?
    let at: Double?

    var toggled: Song {
        Song(title: title, by: by, art: art, playing: !playing, length: length, at: at)
    }
}

nonisolated struct Mix: Decodable {
    let name: String
}

nonisolated struct Wanted: Decodable {
    let uri: String
    let name: String
}

nonisolated struct MusicAction: Encodable {
    let action: String
}

/// Spotify's logo, as their rules ask beside what plays: fetched once from homehub and kept on
/// this phone (it is theirs, so never in a repo or the app). Nothing shows until it's here.
struct SpotifyLogo: View {
    var side: CGFloat = 24  // over Spotify's least, 21
    @State private var image: UIImage?
    private static let kept = URL.applicationSupportDirectory.appending(path: "spotify-white.png")

    var body: some View {
        Group {
            if let image {
                Image(uiImage: image).resizable().interpolation(.high)
                    .frame(width: side, height: side)
                    .accessibilityLabel("Spotify")
            }
        }
        .frame(width: side, height: side)  // its room kept from the start: nothing shifts
        .task { image = await Self.load() }
    }

    private static func load() async -> UIImage? {
        if let data = try? Data(contentsOf: kept), let image = UIImage(data: data) { return image }
        let address = API.live.base.appending(path: "spotify-white.png")
        guard let (data, answer) = try? await URLSession.shared.data(from: address),
              (answer as? HTTPURLResponse)?.statusCode == 200, let image = UIImage(data: data)
        else { return nil }
        try? data.write(to: kept)
        return image
    }
}
