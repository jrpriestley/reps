import HealthKit
import Observation

/// Heart rate from the phone's own sensors (AirPods, a watch) through HealthKit, read live in a
/// workout session while a reps workout is under way. The session is thrown away at the end:
/// nothing is kept in Apple Health, as heart rate is kept on homehub.
@MainActor @Observable
final class HeartRate: NSObject {
    private(set) var bpm: Int?
    private(set) var running = false
    private var starting = false
    private(set) var problem: String?
    /// Started from the top bar to see it, not by a workout: a workout's end doesn't stop it.
    private(set) var byHand = false
    private var byHandUntil: Task<Void, Never>?
    /// Each reading, as it arrives.
    var heard: (Int) -> Void = { _ in }

    private let store = HKHealthStore()
    private var session: HKWorkoutSession?
    private var builder: HKLiveWorkoutBuilder?

    static var available: Bool { HKHealthStore.isHealthDataAvailable() }

    /// Read for this long when started by hand, then stop, so it's never left on by mistake.
    static let byHandFor: Duration = .seconds(600)

    func start(byHand: Bool = false) async {
        // Starting takes a while (permission, then the session): a second tap meanwhile would
        // start a second session over the first.
        guard Self.available, !running, !starting else { return }
        starting = true
        defer { starting = false }
        problem = nil
        self.byHand = byHand
        byHandUntil?.cancel()
        if byHand {
            byHandUntil = Task { [weak self] in
                try? await Task.sleep(for: Self.byHandFor)
                guard !Task.isCancelled else { return }
                await self?.stop()
            }
        }
        do {
            // Writing workouts is asked for only because a live session needs it; none is kept.
            try await store.requestAuthorization(
                toShare: [HKObjectType.workoutType()], read: [HKQuantityType(.heartRate)])
            // A live session needs Workouts allowed as well as Heart Rate (nothing is saved).
            // iOS only says "not authorized", so say what to switch on.
            guard store.authorizationStatus(for: HKObjectType.workoutType()) == .sharingAuthorized
            else {
                problem = "Allow Workouts too: Settings › Health › Data Access & Devices › reps"
                await stop()
                return
            }
            let setup = HKWorkoutConfiguration()
            setup.activityType = .traditionalStrengthTraining
            setup.locationType = .indoor
            let session = try HKWorkoutSession(healthStore: store, configuration: setup)
            let builder = session.associatedWorkoutBuilder()
            builder.dataSource = HKLiveWorkoutDataSource(
                healthStore: store, workoutConfiguration: setup)
            session.delegate = self
            builder.delegate = self
            self.session = session
            self.builder = builder
            session.startActivity(with: .now)
            try await builder.beginCollection(at: .now)
            running = true
        } catch let failed as HKError where failed.code == .errorAuthorizationDenied
                    || failed.code == .errorAuthorizationNotDetermined {
            problem = "Allow Heart Rate and Workouts: Settings › Health › Data Access & Devices › reps"
            await stop()
        } catch {
            problem = "Heart rate: \(error.localizedDescription) (\((error as NSError).code))"
            await stop()
        }
    }

    func stop() async {
        let ending = (session, builder)
        session = nil
        builder = nil
        running = false
        bpm = nil
        byHand = false
        byHandUntil?.cancel()
        ending.0?.end()
        if let builder = ending.1 {
            try? await builder.endCollection(at: .now)
            builder.discardWorkout()
        }
    }

    /// A reading this old is no reading: back to waiting, never a held number.
    static let staleAfter: Duration = .seconds(15)
    private var staleness: Task<Void, Never>?

    private func take(_ reading: Int) {
        guard running, (25...250).contains(reading) else { return }
        bpm = reading
        heard(reading)
        staleness?.cancel()
        staleness = Task { [weak self] in
            try? await Task.sleep(for: Self.staleAfter)
            guard !Task.isCancelled else { return }
            self?.bpm = nil
        }
    }

    private func failed(_ error: Error) {
        problem = "Heart rate stopped: \(error.localizedDescription)"
        Task { await stop() }
    }
}

extension HeartRate: HKLiveWorkoutBuilderDelegate {
    nonisolated func workoutBuilder(
        _ builder: HKLiveWorkoutBuilder, didCollectDataOf collectedTypes: Set<HKSampleType>
    ) {
        let heart = HKQuantityType(.heartRate)
        guard collectedTypes.contains(heart),
              let latest = builder.statistics(for: heart)?.mostRecentQuantity()
        else { return }
        let reading = Int(latest.doubleValue(for: .count().unitDivided(by: .minute())).rounded())
        Task { @MainActor in self.take(reading) }
    }

    nonisolated func workoutBuilderDidCollectEvent(_ builder: HKLiveWorkoutBuilder) {}
}

extension HeartRate: HKWorkoutSessionDelegate {
    nonisolated func workoutSession(
        _ workoutSession: HKWorkoutSession, didChangeTo toState: HKWorkoutSessionState,
        from fromState: HKWorkoutSessionState, date: Date
    ) {}

    nonisolated func workoutSession(_ workoutSession: HKWorkoutSession, didFailWithError error: Error) {
        Task { @MainActor in self.failed(error) }
    }
}
