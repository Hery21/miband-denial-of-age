#if os(iOS)
import NavCore
import UserNotifications

/// Posts notifications, which iOS passes on to the paired band.
final class BandNotifier: NSObject, UNUserNotificationCenterDelegate {
    private let center = UNUserNotificationCenter.current()
    private var lastID: String?

    override init() {
        super.init()
        center.delegate = self
    }

    func requestPermission() async -> Bool {
        (try? await center.requestAuthorization(options: [.alert, .sound])) ?? false
    }

    func send(_ text: BandText, after delay: TimeInterval? = nil) {
        print("BAND [\(text.title)] \(text.body)")
        let content = UNMutableNotificationContent()
        content.title = text.title
        content.body = text.body
        content.sound = .default
        // A fresh ID each time, so every alert is new to the band rather than a silent update.
        let id = UUID().uuidString
        let trigger = delay.map { UNTimeIntervalNotificationTrigger(timeInterval: $0, repeats: false) }
        center.add(UNNotificationRequest(identifier: id, content: content, trigger: trigger))
        // Old directions are useless; keep only the latest in Notification Centre.
        if let lastID { center.removeDeliveredNotifications(withIdentifiers: [lastID]) }
        lastID = id
    }

    // Without this, iOS hides notifications while the app is open.
    func userNotificationCenter(_ center: UNUserNotificationCenter,
                                willPresent notification: UNNotification) async -> UNNotificationPresentationOptions {
        [.banner, .list, .sound]
    }
}
#endif
