import Foundation

/// /api/week: the week.
nonisolated struct WeekData: Decodable {
    let title: String
    let sub: String
    let tiles: [[String]]  // [value, label]
    let days: [WeekDay]
    let note: String
}

nonisolated struct WeekDay: Decodable, Identifiable {
    let name: String
    let day: Int
    let words: String
    let kcal: Int?  // a done day's, roughly
    let state: String  // done, coming or rest
    let session: Int?
    let now: Bool

    var id: String { name }
}

/// /api/history: each finished workout.
nonisolated struct HistoryData: Decodable {
    let sessions: [PastRow]
}

nonisolated struct PastRow: Decodable, Identifiable {
    let id: Int
    let title: String
    let date: String  // yyyy-mm-dd
    let day: String
    let minutes: Int
    let extra: Bool
    let kcal: Int?  // roughly, from heart rate; none without readings
}

/// /api/history/<id>: what was done.
nonisolated struct PastData: Decodable {
    let id: Int
    let title: String
    let day: String
    let tiles: [[String]]
    let rows: [PastLine]
}

nonisolated struct PastLine: Decodable {
    let name: String
    let under: String
    let amount: String
    let icon: String
    let tone: String
}

/// /api/progress: the total lifted each week, and each exercise's line.
nonisolated struct ProgressData: Decodable {
    let weeks: [WeekTotal]
    let lines: [ExerciseLine]
}

nonisolated struct WeekTotal: Decodable, Identifiable {
    let monday: String
    let label: String
    let total: Double
    let cardioKcal: Int?  // none in a week where no workout had any
    let liftingKcal: Int?

    var id: String { monday }
}

nonisolated struct ExerciseLine: Decodable, Identifiable {
    let key: String
    let name: String
    let unit: String
    let icon: String
    let tone: String
    let latest: String
    let points: [LinePoint]

    var id: String { key }
}

nonisolated struct LinePoint: Decodable, Identifiable {
    let day: String
    let label: String
    let value: Double
    let reps: Int?
    let said: String

    var id: String { day }
    var date: Date { Date.fromDay(day) }
}

/// /api/adjust: today's weights and reps.
nonisolated struct AdjustData: Decodable {
    let minutes: Int
    let lifts: [Lift]
    let reps: Int
    let usual: String
    let whose: String
    let choices: [Int]
}

nonisolated struct Lift: Decodable, Identifiable {
    let key: String
    let name: String
    let now: Double
    let loads: [Double]

    var id: String { key }
}

nonisolated struct AdjustSaved: Encodable {
    let minutes: Int
    let reps: Int
    let loads: [String: Double]
}

nonisolated struct GuideData: Decodable {
    let name: String
    let how: HowTo
}

nonisolated struct DevicesData: Decodable {
    let devices: [String]
    let chosen: String
    let linked: Bool
}

nonisolated struct DeviceChosen: Encodable {
    let device: String
}

nonisolated struct MixChosen: Encodable {
    let action = "mix"
    let mix: Int?
}

nonisolated struct MixesData: Decodable {
    let linked: Bool
    let mix: MixRow?
    let mixes: [MixRow]
}

nonisolated struct MixRow: Decodable, Identifiable {
    let id: Int
    let name: String
}

extension Date {
    /// A day as reps sends it, "2026-11-27", at noon (so no timezone moves it).
    nonisolated static func fromDay(_ day: String) -> Date {
        let parts = day.split(separator: "-").compactMap { Int($0) }
        guard parts.count == 3 else { return .now }
        return Calendar.current.date(from: DateComponents(year: parts[0], month: parts[1],
                                                          day: parts[2], hour: 12)) ?? .now
    }
}
