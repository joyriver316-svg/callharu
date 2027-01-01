"""Public /portal asset names. Only the explicit files below may be requested."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GROUPS = {
    'app': (
        'site.css', 'site.js', 'work.js', 'studio.js',
    ),
    'app/bookings': (
        'booking_desk.css', 'store_booking.js', 'store_booking_actions.js', 'store_booking_settings.js',
        'store_booking.css', 'store_booking_settings.css', 'appointment.js',
    ),
    'app/calls': (
        'phone_desk.css', 'dev_outbound.js', 'dev_outbound.css', 'history.js',
        'simulation.js', 'rehearsal.js', 'service.js', 'operations.js',
    ),
    'app/customers': (
        'retention.js',
    ),
    'app/dashboard': (
        'growth.js', 'activation.js', 'executive.js', 'goals.js',
        'progress.js', 'briefing.js', 'advisor.js', 'advisor_voice.js',
        'management_watch.js',
    ),
    'app/messages': (
        'store_messages.js', 'store_messages.css',
    ),
    'app/reports': (
        'report_desk.css', 'store_report.js', 'store_report.css', 'weekly.js',
        'performance.js', 'monthly.js', 'billing.js', 'conversion.js',
        'forecast.js',
    ),
    'app/settings': (
        'settings_desk.js', 'settings_desk.css', 'login.js', 'login.css', 'shop_claims.js',
        'builder.css', 'builder.js',
    ),
    'app/stores': (
        'local_materials.js', 'local_shop.js', 'local_shop.css', 'shop_setup.js',
        'shop_setup.css', 'readiness.js', 'readiness.css', 'store_industry.js',
        'store_intake.js', 'salon.js',
    ),
    'app/tools': (
        'dev_desk.js', 'dev_desk.css', 'api_test.js', 'api_test.css',
        'callback_test.js', 'callback_test.css',
    ),
    'quality/web/diagnosis': (
        'voice_diagnosis.js', 'voice_diagnosis.css',
    ),
    'voice/streaming': (
        'voice_frames.js', 'haru_playback.js',
    ),
}
FILES = {name: ROOT / folder / name for folder, names in GROUPS.items() for name in names}
