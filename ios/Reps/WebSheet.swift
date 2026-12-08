import SwiftUI
import WebKit

/// Spotify's linking, the one thing the app shows in a web view:
/// signed in with the app's token as the sign-in cookie, off to Spotify and back. A link to
/// "/" (reps's "Back to reps") comes back to the app.
struct WebView: UIViewRepresentable {
    let path: String
    let token: String?
    /// Called when the page heads for Today ("/"): the app shows its own instead.
    let home: () -> Void

    func makeCoordinator() -> Coordinator { Coordinator(home: home) }

    func makeUIView(context: Context) -> WKWebView {
        let setup = WKWebViewConfiguration()
        setup.allowsInlineMediaPlayback = true
        let view = WKWebView(frame: .zero, configuration: setup)
        view.navigationDelegate = context.coordinator
        view.isOpaque = false
        view.backgroundColor = .clear
        view.scrollView.contentInsetAdjustmentBehavior = .never
        let url = API.live.base.appending(path: path.hasPrefix("/") ? String(path.dropFirst()) : path)
        let load = { _ = view.load(URLRequest(url: url)) }
        guard let token, let host = url.host(),
              let cookie = HTTPCookie(properties: [
                  .name: "__Host-reps", .value: token, .domain: host, .path: "/",
                  .secure: "TRUE",
              ])
        else {
            load()
            return view
        }
        setup.websiteDataStore.httpCookieStore.setCookie(cookie) { load() }
        return view
    }

    func updateUIView(_ view: WKWebView, context: Context) {}

    final class Coordinator: NSObject, WKNavigationDelegate {
        let home: () -> Void

        init(home: @escaping () -> Void) { self.home = home }

        func webView(
            _ webView: WKWebView, decidePolicyFor action: WKNavigationAction
        ) async -> WKNavigationActionPolicy {
            guard let url = action.request.url else { return .allow }
            if url.host() != API.live.base.host() {
                if action.navigationType == .linkActivated {
                    await UIApplication.shared.open(url)  // Spotify and the like
                }
                return action.navigationType == .linkActivated ? .cancel : .allow
            }
            if url.path() == "/" || url.path().isEmpty {
                home()
                return .cancel
            }
            return .allow
        }
    }
}
