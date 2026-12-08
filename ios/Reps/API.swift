import Foundation

/// reps on homehub, as JSON. docs/spec.md in the reps repo, "The API", lists the routes.
nonisolated struct API: Sendable {
    /// The API version this app was built for; reps says its own in /api/me.
    static let version = 1
    static let live = API(base: URL(string: "https://reps")!)

    let base: URL

    func get<Answer: Decodable>(_ path: String, token: String?) async throws -> Answer {
        try await send(request(path, token: token))
    }

    func post<Answer: Decodable>(
        _ path: String, _ body: some Encodable, token: String?
    ) async throws -> Answer {
        var asked = request(path, token: token)
        asked.httpMethod = "POST"
        asked.setValue("application/json", forHTTPHeaderField: "Content-Type")
        asked.httpBody = try JSONEncoder.reps.encode(body)
        return try await send(asked)
    }

    private func request(_ path: String, token: String?) -> URLRequest {
        var asked = URLRequest(url: URL(string: path, relativeTo: base)!)
        // homehub answers at once, but for Describe: Claude writes the workout, which takes
        // half a minute or so. homehub gives up at 150 s.
        asked.timeoutInterval = path.hasPrefix("/api/describe") ? 160 : 10
        if let token {
            asked.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
        }
        return asked
    }

    private func send<Answer: Decodable>(_ asked: URLRequest) async throws -> Answer {
        let data: Data, response: URLResponse
        do {
            (data, response) = try await URLSession.shared.data(for: asked)
        } catch {
            print("reps: \(asked.url?.absoluteString ?? "") failed: \(error)")
            throw Problem.unreachable(error)
        }
        let status = (response as? HTTPURLResponse)?.statusCode ?? 0
        if status == 401 {
            throw Problem.signedOut
        }
        if status >= 500 {  // homehub's fault, not the request's: worth trying again
            throw Problem.unreachable(URLError(.badServerResponse))
        }
        guard (200..<300).contains(status) else {
            let said = try? JSONDecoder.reps.decode(Refusal.self, from: data)
            throw Problem.refused(said?.error ?? "reps said \(status)")
        }
        return try JSONDecoder.reps.decode(Answer.self, from: data)
    }
}

nonisolated enum Problem: LocalizedError {
    case signedOut, unreachable(Error), refused(String)

    var errorDescription: String? {
        switch self {
        case .signedOut: "Signed out"
        case .unreachable(let error): "Can't reach reps (\(Self.why(error))). Home Wi-Fi?"
        case .refused(let words): words
        }
    }

    /// What went wrong, briefly: enough to tell no network from a certificate refused.
    private static func why(_ error: Error) -> String {
        let found = error as NSError
        return "\(found.domain.replacingOccurrences(of: "NSURLErrorDomain", with: "URL")) "
            + "\(found.code)"
    }
}

nonisolated private struct Refusal: Decodable {
    let error: String
}

nonisolated struct Nothing: Codable {}

// reps speaks snake_case; Swift, camelCase.
extension JSONDecoder {
    nonisolated static var reps: JSONDecoder {
        let decoder = JSONDecoder()
        decoder.keyDecodingStrategy = .convertFromSnakeCase
        return decoder
    }
}

extension JSONEncoder {
    nonisolated static var reps: JSONEncoder {
        let encoder = JSONEncoder()
        encoder.keyEncodingStrategy = .convertToSnakeCase
        return encoder
    }
}
