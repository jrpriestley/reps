import SwiftUI

/// Sign-in: the logo and name, a card with the two fields, the accent button.
struct SignInView: View {
    @Environment(AppModel.self) private var model
    @State private var user = ""
    @State private var password = ""

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            HStack(spacing: 9) {
                Logo(size: 44.8)  // 2.8rem
                Text("reps").font(.ember(1.6, 700)).foregroundStyle(Color.text)
            }
            Panel {
                VStack(alignment: .leading, spacing: 6) {
                    Text("User").font(.emberBody())
                    Field(text: $user, secret: false)
                    Text("Password").font(.emberBody()).padding(.top, 6)
                    Field(text: $password, secret: true, done: signIn)
                    if let problem = model.problem {
                        Text(problem).font(.ember(0.85)).foregroundStyle(Color.danger)
                            .padding(.top, 4)
                    }
                    Button("Sign in", action: signIn)
                        .buttonStyle(RepsButton(primary: true))
                        .disabled(user.isEmpty || password.isEmpty || model.busy)
                        .opacity(user.isEmpty || password.isEmpty ? 0.35 : 1)
                        .padding(.top, 10)
                }
                .foregroundStyle(Color.text)
                .padding(14)
            }
            Text("reps app \(Bundle.main.version)").font(.ember(0.85))
                .foregroundStyle(Color.muted).frame(maxWidth: .infinity)
        }
        .frame(maxWidth: 352)
        .padding(.horizontal, Measure.edge)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(Color.page)
    }

    private func signIn() {
        Task { await model.signIn(user: user, password: password) }
    }
}

/// A field: 48 high, rounded 14, a thin border.
private struct Field: View {
    @Binding var text: String
    let secret: Bool
    var done: () -> Void = {}

    var body: some View {
        Group {
            if secret {
                SecureField("", text: $text).textContentType(.password)
            } else {
                TextField("", text: $text).textContentType(.username)
                    .textInputAutocapitalization(.never).autocorrectionDisabled()
            }
        }
        .font(.ember(1))
        .onSubmit(done)
        .boxed()
    }
}

extension Bundle {
    /// "0.2.1": the version alone.
    var shortVersion: String { infoDictionary?["CFBundleShortVersionString"] as? String ?? "" }

    /// "0.2.1 (202611271721)": the version, and which TestFlight build it is.
    var version: String {
        let build = infoDictionary?["CFBundleVersion"] as? String ?? ""
        return build.count > 3 ? "\(shortVersion) (\(build))" : shortVersion
    }
}
