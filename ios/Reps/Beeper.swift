import AVFoundation
import UIKit

/// The player's sounds: when, pitch, how long; square, to carry over music, which keeps playing underneath. Each comes with a buzz.
@MainActor
final class Beeper {
    enum Sound { case tick, log, on, off, end, done }

    private static let notes: [Sound: [(at: Double, pitch: Double, length: Double)]] = [
        .tick: [(0, 1175, 0.13)],
        .log: [(0, 880, 0.08)],
        .on: [(0, 1320, 0.16), (0.18, 1760, 0.4)],
        .off: [(0, 1320, 0.16), (0.18, 880, 0.4)],
        .end: [(0, 1320, 0.2), (0.24, 1320, 0.2), (0.48, 1760, 0.55)],
        .done: [(0, 523, 0.14), (0.14, 659, 0.14), (0.28, 784, 0.14), (0.42, 1047, 0.45)],
    ]
    private static let quieter: [Sound: Float] = [.log: 0.4, .done: 0.5]
    private static let levels: [String: Float] = ["loud": 1, "quiet": 0.3, "off": 0]

    private let level: Float
    private let engine = AVAudioEngine()
    private let voice = AVAudioPlayerNode()
    private var buffers: [Sound: AVAudioPCMBuffer] = [:]
    private let format = AVAudioFormat(standardFormatWithSampleRate: 44_100, channels: 1)!

    init(level: String) {
        self.level = Self.levels[level] ?? 1
        guard self.level > 0 else { return }
        try? AVAudioSession.sharedInstance().setCategory(.playback, options: [.mixWithOthers])
        try? AVAudioSession.sharedInstance().setActive(true)
        engine.attach(voice)
        engine.connect(voice, to: engine.mainMixerNode, format: format)
        try? engine.start()
        for sound in Self.notes.keys {
            buffers[sound] = render(sound)
        }
    }

    /// Play a sound now, cutting short one playing; or `after` it, so neither is cut.
    func play(_ sound: Sound, after: Bool = false) {
        buzz(sound)
        guard level > 0, let buffer = buffers[sound] else { return }
        if !engine.isRunning { try? engine.start() }
        voice.scheduleBuffer(buffer, at: nil, options: after ? [] : .interrupts)
        voice.play()
    }

    private static var lingering: Beeper?

    /// Keep playing what's playing though the player closes: freed, the engine stops mid-note.
    func linger() {
        Self.lingering = self
        Task {
            try? await Task.sleep(for: .seconds(2))
            if Self.lingering === self { Self.lingering = nil }
        }
    }

    private func buzz(_ sound: Sound) {
        switch sound {
        case .tick, .log: UIImpactFeedbackGenerator(style: .light).impactOccurred()
        case .on, .off: UIImpactFeedbackGenerator(style: .heavy).impactOccurred()
        case .end, .done: UINotificationFeedbackGenerator().notificationOccurred(.success)
        }
    }

    /// The notes as one buffer: square waves, held, then a quick fade, so it doesn't click.
    private func render(_ sound: Sound) -> AVAudioPCMBuffer? {
        let notes = Self.notes[sound] ?? []
        let rate = format.sampleRate
        let seconds = notes.map { $0.at + $0.length }.max() ?? 0
        let frames = AVAudioFrameCount(seconds * rate) + 1
        guard let buffer = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: frames),
              let out = buffer.floatChannelData?[0] else { return nil }
        buffer.frameLength = frames
        let loudness = (Self.quieter[sound] ?? 0.95) * level * 0.35
        for note in notes {
            let first = Int(note.at * rate)
            let count = Int(note.length * rate)
            for frame in 0..<count where first + frame < Int(frames) {
                let time = Double(frame) / rate
                let wave: Float = sin(2 * .pi * note.pitch * time) >= 0 ? 1 : -1
                let fade = time < note.length * 0.7 ? 1
                    : Float(pow(0.001, (time - note.length * 0.7) / (note.length * 0.3)))
                out[first + frame] += wave * loudness * fade
            }
        }
        return buffer
    }
}
