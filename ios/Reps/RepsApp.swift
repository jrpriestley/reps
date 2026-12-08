import SwiftUI

@main
struct RepsApp: App {
    @State private var model = AppModel()

    var body: some Scene {
        WindowGroup {
            RootView()
                .environment(model)
                .tint(.accent)
        }
    }
}

struct RootView: View {
    @Environment(AppModel.self) private var model
    @Environment(\.scenePhase) private var phase
    @Environment(\.accessibilityReduceMotion) private var still
    @AppStorage(Theme.key) private var theme = Theme.system.rawValue
    @State private var tab = Tab.today
    /// Spotify's linking in a web view, or nil.
    @State private var web: String?
    /// Today's own pages: Today, then Change, then Create.
    @State private var page = TodayPage.today

    enum TodayPage { case today, change, create }

    /// A native page over the tab: a past workout, an exercise's line, Adjust, a guide, Music.
    @State private var screen: Screen?
    @State private var line: ExerciseLine?

    enum Screen: Equatable {
        case past(Int), line, adjust(Int), guide(String), music, add
        case mixes, mix(Int), stage(Int, String), workouts, createSaved, theme, builder(Int?)
    }

    var body: some View {
        Group {
            if model.signedIn, let player = model.player {
                PlayerView(player: player)  // a workout under way: the player has the screen
            } else if model.signedIn {
                VStack(spacing: 0) {
                    TopBar()
                    Group {
                        // Only Spotify's own pages: the app's links open its screens instead.
                        if let web, web.hasPrefix("/spotify") {
                            WebView(path: web, token: model.token, home: goHome)
                                .id(web)  // a new page for each place
                        } else if let screen {
                            native(screen)
                        } else if tab == .me {
                            SettingsView(web: $web, music: { screen = .music },
                                         workouts: { screen = .workouts },
                                         theme: { screen = .theme })
                        } else if tab == .week {
                            WeekView { screen = .past($0) }
                        } else if tab == .history {
                            HistoryView(open: { screen = .past($0) },
                                        line: { line = $0; screen = .line })
                        } else {
                            switch page {
                            case .change:
                                ChangeView(back: { page = .today }, create: { page = .create })
                            case .create:
                                CreateView(back: { page = .change }, done: { page = .today })
                            case .today:
                                TodayView(web: $web) { page = .change }
                            }
                        }
                    }
                    // Every page the same margin on all four sides; a web page is Spotify's own.
                    .padding(web == nil ? Measure.edge : 0)
                    .frame(maxWidth: web == nil ? Measure.column : .infinity)
                    .frame(maxWidth: .infinity)
                    .frame(maxHeight: .infinity, alignment: .top)
                    // A new tab, page or screen fades in, quickly; at once where less motion
                    // is asked for.
                    .animation(still ? nil : .easeOut(duration: 0.18), value: tab)
                    .animation(still ? nil : .easeOut(duration: 0.18), value: page)
                    .animation(still ? nil : .easeOut(duration: 0.18), value: screen)
                    TabBar(chosen: tab) { chosen in
                        tab = chosen
                        page = .today
                        screen = nil
                        web = nil
                        if chosen == .today {
                            Task { await model.refresh() }
                        }
                    }
                }
                .background(Color.page)
            } else {
                SignInView()
            }
        }
        // A theme's colours are worked out as each view is drawn: drawn afresh when it
        // changes. Only what's below is new; the tab, page and screen open stay.
        .id(theme)
        .preferredColorScheme(Theme(rawValue: theme)?.scheme)
        .task {
            await Typeface.shared.load()
            #if DEBUG
            // For trying sign-in from the-mac's simulator: -tryUser NAME -tryPassword WORDS.
            let given = UserDefaults.standard
            if let user = given.string(forKey: "tryUser"),
               let password = given.string(forKey: "tryPassword") {
                await model.signIn(user: user, password: password)
            }
            if let open = given.string(forKey: "openTab").flatMap(Tab.init(rawValue:)) {
                tab = open  // -openTab me, week or history
            }
            switch given.string(forKey: "openScreen") {  // -openScreen past, adjust or guide
            case "past": screen = .past(3)  // the demo history's first
            case "adjust": screen = .adjust(45)
            case "guide": screen = .guide("goblet-squat")
            case "add": screen = .add
            case "mixes": screen = .mixes
            case "mix": screen = .mix(1)
            case "stage": screen = .stage(1, "lifting")
            case "workouts": screen = .workouts
            case "createSaved": screen = .createSaved
            case "theme": screen = .theme
            case "builder": screen = .builder(1)  // the demo's Leg day
            case "builderNew": screen = .builder(nil)
            case "music": screen = .music
            default: break
            }
            if let style = given.string(forKey: "demoPlay") {  // -demoPlay guided|timed
                model.playDemo(style: style)
            }
            switch given.string(forKey: "openPage") {  // -openPage change, or create
            case "change": page = .change
            case "create": page = .create
            default: break
            }
            #endif
            await model.refresh()
        }
        // Back in the app, Today, and whether a workout is on, may have moved.
        .onChange(of: phase) { _, now in
            if now == .active {
                Task { await model.refresh() }
                model.spotify.resume()
            } else if now == .background {
                model.spotify.pause()  // Spotify asks to be let go
            }
        }
        // Spotify coming back after it asked to let reps control it.
        .onOpenURL { model.spotify.handle($0) }
        // Today's links to the app's own screens.
        .onChange(of: web) { _, now in
            guard let now else { return }
            if now.hasPrefix("/adjust") {
                let minutes = Int(now.split(separator: "=").last ?? "") ?? 0
                web = nil
                screen = .adjust(minutes)
            } else if now == "/generate/add" {
                web = nil
                screen = .add
            } else if now.hasPrefix("/how/") {
                web = nil
                screen = .guide(String(now.dropFirst(5)))
            }
        }
        .onChange(of: model.started) {
            tab = .today
            web = nil
            page = .today
        }
    }

    @ViewBuilder private func native(_ shown: Screen) -> some View {
        switch shown {
        case .past(let number): PastView(number: number) { screen = nil }
        case .line:
            if let line { LineView(line: line) { screen = nil } }
        case .adjust(let minutes): AdjustView(minutes: minutes) { screen = nil }
        case .guide(let key): GuideView(key: key) { screen = nil }
        case .music:
            MusicPage(back: { screen = nil }, link: { web = "/spotify/link" }) { screen = .mixes }
        case .mixes: MixesView(back: { screen = .music }) { screen = .mix($0) }
        case .mix(let number):
            MixView(number: number, back: { screen = .mixes }) { screen = .stage(number, $0) }
        case .stage(let number, let stage):
            StageView(number: number, stage: stage) { screen = .mix(number) }
        case .workouts:
            WorkoutsView(back: { screen = nil }) { screen = .createSaved }
        case .createSaved:
            CreateView(keeping: true, back: { screen = .workouts }, done: { screen = .workouts })
        case .add: AddView { screen = nil }
        case .theme: ThemeView { screen = nil }
        case .builder(let number):
            BuilderView(number: number, back: { screen = nil }, done: { screen = nil })
        }
    }

    private func goHome() {
        if web?.hasPrefix("/spotify") == true {  // linked: back to Music, which says so
            web = nil
            screen = .music
            return
        }
        tab = .today
        web = nil
        Task { await model.refresh() }
    }
}
