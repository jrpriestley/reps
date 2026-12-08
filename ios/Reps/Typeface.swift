import CoreText
import Observation
import SwiftUI

/// Amazon Ember: fetched from homehub and kept on this phone, never part of
/// the app (its files stay out of every repo). homehub serves it as TrueType for the app, named
/// "Reps Ember" (CoreText needs a font's name). Until it's here, the system font stands
/// in.
@MainActor @Observable
final class Typeface {
    static let shared = Typeface()

    /// PostScript names by file, once registered.
    private(set) var names: [String: String] = [:]

    private static let files = [
        "ember-400": "RepsEmber-Regular", "ember-600": "RepsEmber-SemiBold",
        "ember-700": "RepsEmber-Bold", "ember-display-700": "RepsEmberDisplay-Bold",
    ]
    private let kept = URL.applicationSupportDirectory.appending(path: "fonts")

    func load() async {
        try? FileManager.default.createDirectory(at: kept, withIntermediateDirectories: true)
        for (file, name) in Self.files where names[file] == nil {
            let local = kept.appending(path: "\(file).ttf")
            if !FileManager.default.fileExists(atPath: local.path()) {
                await fetch(file, to: local)
            }
            guard FileManager.default.fileExists(atPath: local.path()) else { continue }
            var problem: Unmanaged<CFError>?
            CTFontManagerRegisterFontsForURL(local as CFURL, .process, &problem)
            names[file] = name  // registered now, or by an earlier launch: either will do
        }
    }

    private func fetch(_ file: String, to local: URL) async {
        let address = API.live.base.appending(path: "\(file).ttf")
        guard let (data, answer) = try? await URLSession.shared.data(from: address),
              (answer as? HTTPURLResponse)?.statusCode == 200
        else { return }
        try? data.write(to: local)
    }

    /// The font for text: Ember at this weight (400, 600 or 700), or the system's.
    func text(_ size: CGFloat, _ weight: Int = 400) -> Font {
        let file = weight >= 700 ? "ember-700" : weight >= 600 ? "ember-600" : "ember-400"
        let heavy: Font.Weight = weight >= 700 ? .bold : weight >= 600 ? .semibold : .regular
        guard let name = names[file] else {
            return .system(size: size, weight: heavy)
        }
        return .custom(name, fixedSize: size)
    }

    /// Big numbers and titles: Ember Display, bold.
    func display(_ size: CGFloat) -> Font {
        guard let name = names["ember-display-700"] else {
            return .system(size: size, weight: .bold)
        }
        return .custom(name, fixedSize: size)
    }
}

extension Font {
    /// Sizes in rem (16 points): ``ember(0.83)`` is 0.83 × 16.
    static func ember(_ rem: CGFloat, _ weight: Int = 400) -> Font {
        Typeface.shared.text(16 * rem, weight)
    }

    /// Body text, 15 points.
    static func emberBody(_ weight: Int = 400) -> Font {
        Typeface.shared.text(15, weight)
    }

    static func emberDisplay(_ rem: CGFloat) -> Font {
        Typeface.shared.display(16 * rem)
    }
}
