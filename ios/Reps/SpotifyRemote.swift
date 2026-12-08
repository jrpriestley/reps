import SpotifyiOS
import SwiftUI

/// Spotify on this phone, controlled directly (Spotify's App Remote): it wakes the Spotify app
/// with the playlist reps wants, so the phone is never "not found", and its buttons answer at
/// once, with no round trip through homehub. Speakers elsewhere stay homehub's to control.
///
/// No iOS permission is asked for; the first time, Spotify asks once to let reps control it,
/// in its own app, and comes back. Its token is kept in the Keychain on this phone.
@MainActor @Observable
final class SpotifyRemote: NSObject {
    static let redirect = URL(string: "reps://spotify")!
    private static let chosenKey = "musicOnThisPhone"

    /// Whether music plays on this phone (Settings → Music); remembered on the phone.
    var onPhone: Bool = UserDefaults.standard.bool(forKey: chosenKey) {
        didSet {
            UserDefaults.standard.set(onPhone, forKey: Self.chosenKey)
            if !onPhone { appRemote?.disconnect() }
        }
    }
    private(set) var connected = false
    private(set) var song: PhoneSong?
    private(set) var problem: String?
    private var appRemote: SPTAppRemote?

    /// Spotify's ID for reps's app (not a secret), from homehub: set once it's known.
    func configure(clientID: String) {
        guard appRemote == nil, !clientID.isEmpty else { return }
        let setup = SPTConfiguration(clientID: clientID, redirectURL: Self.redirect)
        let remote = SPTAppRemote(configuration: setup, logLevel: .none)
        remote.connectionParameters.accessToken = Keychain.spotifyToken
        remote.delegate = self
        appRemote = remote
    }

    /// Start a playlist on this phone: Spotify opens with it (asking once, the first time,
    /// to let reps control it) and comes back; or, already connected, it just plays.
    func play(_ uri: String) {
        guard let appRemote else { return }
        if appRemote.isConnected {
            appRemote.playerAPI?.play(uri, callback: nil)
        } else {
            appRemote.authorizeAndPlayURI(uri) { [weak self] installed in
                Task { @MainActor in
                    if !installed { self?.problem = "Install Spotify to play on this phone" }
                }
            }
        }
    }

    /// Spotify coming back to reps, with the token in the address.
    func handle(_ url: URL) {
        guard let appRemote, url.scheme == Self.redirect.scheme else { return }
        let given = appRemote.authorizationParameters(from: url)
        if let token = given?[SPTAppRemoteAccessTokenKey] {
            Keychain.spotifyToken = token
            appRemote.connectionParameters.accessToken = token
            appRemote.connect()
        } else if let said = given?[SPTAppRemoteErrorDescriptionKey] {
            problem = said
        }
    }

    /// Back in reps: connect again (Spotify asks this of apps that use it).
    func resume() {
        guard onPhone, let appRemote, appRemote.connectionParameters.accessToken != nil,
              !appRemote.isConnected else { return }
        appRemote.connect()
    }

    /// Leaving reps: let Spotify go (it may stop the stream otherwise).
    func pause() {
        if appRemote?.isConnected == true { appRemote?.disconnect() }
    }

    // The buttons: the strip changes at once, then Spotify says what it did.

    func toggle() {
        guard let player = appRemote?.playerAPI, let song else { return }
        self.song = song.with(playing: !song.playing)
        if song.playing { player.pause(nil) } else { player.resume(nil) }
    }

    func next() { appRemote?.playerAPI?.skip(toNext: nil) }
    func previous() { appRemote?.playerAPI?.skip(toPrevious: nil) }

    func seek(by seconds: Double) {
        guard let song else { return }
        let to = max(0, min(song.length, song.at + seconds))
        self.song = song.with(at: to)
        appRemote?.playerAPI?.seek(toPosition: Int(to * 1000), callback: nil)
    }

    fileprivate func heard(_ state: SPTAppRemotePlayerState) {
        song = PhoneSong(title: state.track.name, by: state.track.artist.name,
                         playing: !state.isPaused, length: Double(state.track.duration) / 1000,
                         at: Double(state.playbackPosition) / 1000, heard: .now)
    }

    fileprivate func linked(_ remote: SPTAppRemote) {
        connected = true
        problem = nil
        remote.playerAPI?.delegate = self
        remote.playerAPI?.subscribe(toPlayerState: nil)
        remote.playerAPI?.getPlayerState { [weak self] state, _ in
            guard let state = state as? SPTAppRemotePlayerState else { return }
            Task { @MainActor in self?.heard(state) }
        }
    }

    /// The connection ended; ``failed``: it never began (Spotify asleep, or not allowed).
    fileprivate func unlinked(failed: Bool) {
        connected = false
        if failed { problem = "Spotify isn't answering: press play to open it" }
    }
}

/// What the Spotify app on this phone is playing, as it last said.
struct PhoneSong: Equatable {
    let title: String
    let by: String
    let playing: Bool
    let length: Double  // seconds
    let at: Double  // seconds, when heard
    let heard: Date

    func with(playing: Bool) -> PhoneSong {
        PhoneSong(title: title, by: by, playing: playing, length: length, at: now, heard: .now)
    }

    func with(at: Double) -> PhoneSong {
        PhoneSong(title: title, by: by, playing: playing, length: length, at: at, heard: .now)
    }

    /// Where it is now: moved on since heard, while playing.
    var now: Double { playing ? min(length, at + Date.now.timeIntervalSince(heard)) : at }
}

// Spotify calls these on the main thread (its framework says so).
extension SpotifyRemote: @preconcurrency SPTAppRemoteDelegate, @preconcurrency
    SPTAppRemotePlayerStateDelegate {
    func appRemoteDidEstablishConnection(_ appRemote: SPTAppRemote) { linked(appRemote) }

    func appRemote(_ appRemote: SPTAppRemote, didFailConnectionAttemptWithError error: Error?) {
        unlinked(failed: true)
    }

    func appRemote(_ appRemote: SPTAppRemote, didDisconnectWithError error: Error?) {
        unlinked(failed: false)
    }

    func playerStateDidChange(_ playerState: SPTAppRemotePlayerState) { heard(playerState) }
}
