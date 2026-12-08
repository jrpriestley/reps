import SwiftUI

/// The look chosen on this phone (Settings → Theme), as curfew's: System follows the phone;
/// Paper and Ocean are light, Midnight and Forest dark, each its own colours over Light's or
/// Dark's. The stages keep their colours in every one.
nonisolated enum Theme: String, CaseIterable {
    case system, light, dark, paper, ocean, midnight, forest

    static let key = "theme"

    /// Read wherever a colour is worked out, any thread: the phone's own store is safe for that.
    static var current: Theme {
        Theme(rawValue: UserDefaults.standard.string(forKey: key) ?? "") ?? .system
    }

    var name: String { rawValue.capitalized }

    var scheme: ColorScheme? {
        switch self {
        case .system: nil
        case .light, .paper, .ocean: .light
        case .dark, .midnight, .forest: .dark
        }
    }

    enum Role { case page, surface, surface2, text, muted, border, accent, onAccent, hero1, hero2 }

    /// A theme's own colours; what it leaves out is Light's or Dark's.
    static let colours: [Theme: [Role: UInt32]] = [
        .paper: [.page: 0xF2EDE3, .surface: 0xFBF8F1, .surface2: 0xF1EBDF, .text: 0x2A241C,
                 .muted: 0x6A6152, .border: 0xE2D9C9, .accent: 0xA8461C, .hero1: 0xC4561F,
                 .hero2: 0x6E2A0C],
        .ocean: [.page: 0xE7F0F5, .surface: 0xFFFFFF, .surface2: 0xEEF5F9, .text: 0x0D2330,
                 .muted: 0x4B6370, .border: 0xD2E1E9, .accent: 0x0A6C8C, .hero1: 0x0E86A8,
                 .hero2: 0x08425A],
        .midnight: [.page: 0x090E1C, .surface: 0x121A2E, .surface2: 0x1A2440, .text: 0xE6EBF7,
                    .muted: 0x9AA6C4, .border: 0x253152, .accent: 0x8DB3FF, .onAccent: 0x0A1330,
                    .hero1: 0x2A4B9A, .hero2: 0x0D1A40],
        .forest: [.page: 0x0B120D, .surface: 0x141D16, .surface2: 0x1D2A20, .text: 0xE5EEE6,
                  .muted: 0x9FB2A3, .border: 0x29372C, .accent: 0x7FD08E, .onAccent: 0x06200D,
                  .hero1: 0x2F7A43, .hero2: 0x0F2A17],
    ]
}

/// reps's look: its colours (light, then dark, then a theme's own), and its sizes.
extension Color {
    static let page = Color(.page, light: 0xEEF1F0, dark: 0x0B1211)  // --bg
    static let surface = Color(.surface, light: 0xFFFFFF, dark: 0x141E1C)
    static let surface2 = Color(.surface2, light: 0xF2F5F4, dark: 0x1D2A27)
    static let text = Color(.text, light: 0x10201D, dark: 0xE9F1EE)
    static let muted = Color(.muted, light: 0x566661, dark: 0x9DB0AA)
    static let border = Color(.border, light: 0xDDE4E1, dark: 0x263531)
    static let accent = Color(.accent, light: 0x00796B, dark: 0x35C9B2)
    static let onAccent = Color(.onAccent, light: 0xFFFFFF, dark: 0x04211C)
    static let danger = Color(light: 0xB3261E, dark: 0xFF8A80)
    static let hero1 = Color(.hero1, light: 0x00897B, dark: 0x00796B)
    static let hero2 = Color(.hero2, light: 0x00463F, dark: 0x002F2A)
    /// The white button's words on the card: its deep colour, whatever the theme.
    static let onHeroButton = Color(.hero2, light: 0x00463F, dark: 0x00463F)
    /// Words on a stage's colour: white in light; in dark, where the colours are bright, dark.
    static let onTone = Color(light: 0xFFFFFF, dark: 0x04211C)

    // A colour for each stage, wherever it appears.
    static let warmup = Color(light: 0xC77700, dark: 0xF2A93B)
    static let lifting = Color(light: 0x00796B, dark: 0x35C9B2)
    static let flatout = Color(light: 0xD0342C, dark: 0xFF6F61)
    static let steady = Color(light: 0x1F6FD0, dark: 0x6EA8FF)
    static let cooldown = Color(light: 0x7A4FC9, dark: 0xB794F6)
    static let all = Color(light: 0x566661, dark: 0x9DB0AA)
    static let rest = Color(light: 0x8C9A96, dark: 0x5E6D69)  // nothing to do: quieter than all

    /// A stage's colour by its name (``shown.tone_of``).
    static func tone(_ name: String) -> Color {
        switch name {
        case "warmup": .warmup
        case "flatout": .flatout
        case "steady": .steady
        case "cooldown": .cooldown
        case "all": .all
        case "rest": .rest
        default: .lifting
        }
    }

    /// A colour for each theme. iOS works it out on whichever thread is drawing, not only the
    /// main one, so this must not be tied to the main actor, or it crashes.
    nonisolated init(light: UInt32, dark: UInt32) {
        self.init(uiColor: UIColor { @Sendable traits in
            UIColor(hex: traits.userInterfaceStyle == .dark ? dark : light)
        })
    }

    /// A colour a theme may have its own of.
    nonisolated init(_ role: Theme.Role, light: UInt32, dark: UInt32) {
        self.init(uiColor: UIColor { @Sendable traits in
            if let own = Theme.colours[Theme.current]?[role] { return UIColor(hex: own) }
            return UIColor(hex: traits.userInterfaceStyle == .dark ? dark : light)
        })
    }

    nonisolated init(hex: UInt32) {
        self.init(uiColor: UIColor(hex: hex))
    }
}

extension UIColor {
    nonisolated convenience init(hex: UInt32) {
        self.init(red: CGFloat((hex >> 16) & 0xFF) / 255, green: CGFloat((hex >> 8) & 0xFF) / 255,
                  blue: CGFloat(hex & 0xFF) / 255, alpha: 1)
    }
}

/// Measures, in points.
enum Measure {
    static let radius: CGFloat = 18  // --radius
    static let control: CGFloat = 14  // buttons and fields
    static let countdown: CGFloat = 6  // a countdown's strip, along a control's bottom
    static let gap: CGFloat = 11  // --gap, 0.7rem
    static let edge: CGFloat = 13  // the page's side margin, 0.8rem
    static let touch: CGFloat = 48  // every control's height
    /// The widest a page is, centred: an iPad's screen shows the phone's column, not cards
    /// stretched across it.
    static let column: CGFloat = 640
}

/// One of reps's icons (web/icons.py's paths): stroked, in the text's colour.
struct Glyph: View {
    let name: String
    var size: CGFloat = 20.8  // 1.3rem

    init(_ name: String, size: CGFloat = 20.8) {
        self.name = name
        self.size = size
    }

    var body: some View {
        Image("icon-\(name)")
            .renderingMode(.template)
            .resizable()
            .frame(width: size, height: size)
    }
}

/// The logo: the accent tile with the dumbbell's bars, as the top bar and sign-in show it.
struct Logo: View {
    var size: CGFloat = 28.8  // 1.8rem

    var body: some View {
        RoundedRectangle(cornerRadius: size / 4)
            .fill(Color.accent)
            .overlay(
                Image("logo-bars").renderingMode(.template).resizable()
                    .foregroundStyle(Color.onAccent))
            .frame(width: size, height: size)
    }
}

/// A row's chip: the stage's icon on a pale wash of its colour.
struct Chip: View {
    let icon: String
    let tone: String

    var body: some View {
        RoundedRectangle(cornerRadius: 12)
            .fill(Color.tone(tone).opacity(0.15))
            .overlay(Glyph(icon).foregroundStyle(Color.tone(tone)))
            .frame(width: 37.6, height: 37.6)  // 2.35rem
    }
}

/// A white card on the page.
struct Panel<Inside: View>: View {
    @ViewBuilder let inside: Inside

    var body: some View {
        inside
            .background(Color.surface, in: RoundedRectangle(cornerRadius: Measure.radius))
            .overlay(RoundedRectangle(cornerRadius: Measure.radius)
                .strokeBorder(Color.border))
            .clipShape(RoundedRectangle(cornerRadius: Measure.radius))
            .shadow(color: .black.opacity(0.06), radius: 9, y: 4)
    }
}

/// A button: 48 high, rounded 14; primary is the accent, filled.
struct RepsButton: ButtonStyle {
    var primary = false
    var big = false
    @Environment(\.accessibilityReduceMotion) private var still

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.ember(big ? 1.1 : 0.9375, primary ? 700 : 600))
            .frame(maxWidth: .infinity, minHeight: big ? 54 : Measure.touch)
            .foregroundStyle(primary ? Color.onAccent : Color.text)
            .background(
                primary ? Color.accent : configuration.isPressed ? Color.surface2 : Color.surface,
                in: RoundedRectangle(cornerRadius: Measure.control))
            .overlay(RoundedRectangle(cornerRadius: Measure.control)
                .strokeBorder(primary ? Color.clear : Color.border))
            .brightness(configuration.isPressed && primary ? -0.06 : 0)
            .scaleEffect(configuration.isPressed && !still ? 0.98 : 1)  // a press settles
            .animation(still ? nil : .easeOut(duration: 0.12), value: configuration.isPressed)
    }
}
