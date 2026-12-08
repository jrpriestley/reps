import Foundation
import Security

/// Secrets kept in the Keychain on this phone only: the sign-in token, and Spotify's (for
/// waking the Spotify app and controlling it directly).
enum Keychain {
    static var token: String? {
        get { read("reps-token") }
        set { write("reps-token", newValue) }
    }

    static var spotifyToken: String? {
        get { read("spotify-token") }
        set { write("spotify-token", newValue) }
    }

    private static func read(_ account: String) -> String? {
        var found: AnyObject?
        let status = SecItemCopyMatching(query(account, returning: true) as CFDictionary, &found)
        guard status == errSecSuccess, let data = found as? Data else { return nil }
        return String(data: data, encoding: .utf8)
    }

    private static func write(_ account: String, _ value: String?) {
        SecItemDelete(query(account) as CFDictionary)
        guard let value else { return }
        var adding = query(account)
        adding[kSecValueData as String] = Data(value.utf8)
        adding[kSecAttrAccessible as String] = kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly
        SecItemAdd(adding as CFDictionary, nil)
    }

    private static func query(_ account: String, returning: Bool = false) -> [String: Any] {
        var asked: [String: Any] = [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrAccount as String: account,
        ]
        if returning {
            asked[kSecReturnData as String] = true
            asked[kSecMatchLimit as String] = kSecMatchLimitOne
        }
        return asked
    }
}
