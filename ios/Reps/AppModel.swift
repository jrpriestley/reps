import Foundation
import Observation

/// What the app knows: the token, who it is, and Today. In demo mode (launched with `-demo`,
/// for screenshots) it shows a saved Today and never asks homehub.
@MainActor @Observable
final class AppModel {
    private(set) var token: String?
    private(set) var me: Me?
    private(set) var today: Today?
    private(set) var settings: SettingsData?
    private(set) var problem: String?
    private(set) var busy = false
    let heart = HeartRate()
    let spotify = SpotifyRemote()
    /// Goes up with each workout started here, so the player opens.
    private(set) var started = 0

    /// Readings go to homehub at most this often; HealthKit may give several a second.
    private let sendEvery: TimeInterval = 5
    /// The workout's calories so far, roughly, as homehub reckons them from its readings.
    private(set) var kcal: Int?
    private var sentAt = Date.distantPast

    private let api = API.live
    private let demo = ProcessInfo.processInfo.arguments.contains("-demo")

    init() {
        token = demo ? "demo" : Keychain.token
        #if DEBUG
        if let given = UserDefaults.standard.string(forKey: "useToken") {  // simulator tests
            token = given
        }
        busy = demo && ProcessInfo.processInfo.arguments.contains("-demoBusy")  // screenshots
        if demo && ProcessInfo.processInfo.arguments.contains("-demoPlay") { kcal = 214 }
        #endif
        listenToHeart()
    }

    private func listenToHeart() {
        heart.heard = { [weak self] bpm in
            Task { await self?.send(bpm) }
        }
    }

    /// Heart rate is read while a workout is under way; or when asked, to see it (``checkHeart``).
    func followWorkout() async {
        guard !demo, let today else { return }
        if today.active && !heart.running {
            await heart.start()
        } else if !today.active && heart.running && !heart.byHand {
            await heart.stop()
        }
    }

    /// The top bar's heart: start reading the heart rate now, workout or not, or stop.
    func checkHeart() async {
        if heart.running {
            await heart.stop()
        } else {
            await heart.start(byHand: !(today?.active ?? false))
        }
    }

    private func send(_ bpm: Int) async {
        guard Date.now.timeIntervalSince(sentAt) >= sendEvery else { return }
        sentAt = .now
        let said: HeartSent? = try? await api.post("/api/heart", Beat(bpm: bpm), token: token)
        if let said { kcal = said.active ? said.kcal : nil }
        if said?.active == false && !heart.byHand {  // the workout is over
            await heart.stop()
            await refresh()
        }
    }

    var signedIn: Bool { token != nil }

    /// Whether reps has moved on past what this app understands.
    var outdated: Bool { (me?.api ?? API.version) > API.version }

    func signIn(user: String, password: String) async {
        await doing {
            let given: Token = try await api.post(
                "/api/login", SignIn(user: user, password: password), token: nil)
            Keychain.token = given.token
            token = given.token
            await refresh()
        }
    }

    func signOut() async {
        if !demo {
            let _: Nothing? = try? await api.post("/api/logout", Nothing(), token: token)
        }
        await heart.stop()
        Keychain.token = nil
        token = nil
        me = nil
        today = nil
    }

    func refresh(minutes: Int? = nil) async {
        guard signedIn else { return }
        if demo {
            me = Demo.me
            today = Demo.today
            return
        }
        await doing(quietly: minutes == nil) {
            let asked = minutes.map { "/api/today?minutes=\($0)" } ?? "/api/today"
            async let who: Me = api.get("/api/me", token: token)
            async let plan: Today = api.get(asked, token: token)
            (me, today) = try await (who, plan)
        }
        await followWorkout()
    }

    private(set) var change: ChangeData?
    /// The workout under way, playing here; nil when Today shows.
    private(set) var player: Player?

    #if DEBUG
    /// The demo workout in the player, in a style: for screenshots.
    func playDemo(style: String) {
        player = Player(Demo.session.styled(style), token: nil) { [weak self] in self?.player = nil }
        let at = UserDefaults.standard.double(forKey: "demoAt")  // -demoAt 500: Timed, paused there
        let live = ProcessInfo.processInfo.arguments.contains("-demoLive")  // or playing on
        if at > 0 { player?.demoRun(at: at, live: live) }
    }
    #endif

    /// Open the workout under way in the player.
    func play() async {
        guard !demo else { return }
        await doing {
            let session: SessionData = try await api.get("/api/session", token: token)
            player = Player(session, token: token) { [weak self] in
                self?.player = nil
                Task { await self?.refresh() }
            }
        }
    }

    func loadChange() async {
        if demo {
            change = Demo.change
            return
        }
        await doing(quietly: true) {
            change = try await api.get("/api/change", token: token)
        }
    }

    /// Choose today's: a saved workout (nil: the coach's), a class, or one made here. Return
    /// what went wrong, or nil once Today has it.
    func choose(_ path: String, _ body: some Encodable) async -> String? {
        guard !demo else { return nil }
        busy = true
        defer { busy = false }
        do {
            let _: Said = try await api.post(path, body, token: token)
            await refresh()
            return nil
        } catch {
            return error.localizedDescription
        }
    }

    func loadSettings() async {
        if demo {
            settings = Demo.settings
            return
        }
        await doing(quietly: true) {
            settings = try await api.get("/api/settings", token: token)
        }
    }

    /// Save an area's settings; return what's wrong, or nil once saved.
    func saveSettings(_ area: String, _ values: some Encodable) async -> String? {
        guard !demo else { return nil }
        busy = true
        defer { busy = false }
        do {
            settings = try await api.post("/api/settings/\(area)", values, token: token)
            await refresh()
            return nil
        } catch {
            return error.localizedDescription
        }
    }

    func start(style: String) async {
        guard !demo else { return }
        await doing {
            let _: Nothing = try await api.post(
                "/api/start", Start(minutes: today?.plan.minutes, style: style), token: token)
            // The player first: Today refreshed before it would show Resume for a moment.
            kcal = nil
            await play()
            started += 1
            await refresh()
        }
    }

    /// Work asked for shows as busy on its button; a refresh in the background (`quietly`)
    /// doesn't, or every tab tapped would flash the strip on Start.
    private func doing(quietly: Bool = false, _ work: () async throws -> Void) async {
        if !quietly { busy = true }
        problem = nil
        defer { if !quietly { busy = false } }
        do {
            try await work()
        } catch Problem.signedOut {
            Keychain.token = nil
            token = nil
        } catch {
            problem = error.localizedDescription
        }
    }
}

/// A saved Today, from reps's own coach, for screenshots without signing in.
enum Demo {
    static let me = load(Me.self, "demo-me")
    static let today = load(Today.self, ProcessInfo.processInfo.arguments.contains("-demoClass")
                            ? "demo-today-class" : "demo-today")
    static let settings = load(SettingsData.self, "demo-settings")
    static let change = load(ChangeData.self, "demo-change")
    static let session = load(SessionData.self, arguments.contains("-demoHill") ? "demo-session-hill"
                              : arguments.contains("-demoClass") ? "demo-session-class" : "demo-session")
    private static var arguments: [String] { ProcessInfo.processInfo.arguments }

    private static func load<Kept: Decodable>(_ kind: Kept.Type, _ name: String) -> Kept {
        let file = Bundle.main.url(forResource: name, withExtension: "json")!
        return try! JSONDecoder.reps.decode(kind, from: Data(contentsOf: file))
    }
}
