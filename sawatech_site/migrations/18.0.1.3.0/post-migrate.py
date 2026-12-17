# Product records are noupdate: refresh the gym card (new features, videos) after the gym module update.
from odoo import api, SUPERUSER_ID

GYM = {
    'description_en': 'Sells memberships and plans, checks members in at the door, books classes and personal training, '
                      'pays trainers salary and commissions, builds workout and diet plans with a schedule for every '
                      'member, and keeps machines as fixed assets.',
    'description_ar': 'يبيع الاشتراكات والباقات، ويسجّل دخول الأعضاء عند البوابة، ويحجز الحصص والتدريب الشخصي، ويحسب '
                      'مرتبات المدربين وعمولاتهم، ويعمل برامج التمارين والتغذية بجدول لكل مشترك، ويسجّل الأجهزة كأصول ثابتة.',
    'features_en': 'Trainers as staff with salary & commission\nWorkout plans & member schedules\nDiet plans\nMachines as fixed assets',
    'features_ar': 'المدربين كموظفين بمرتب وعمولة\nبرامج التمارين وجدول لكل مشترك\nبرامج التغذية\nالأجهزة كأصول ثابتة',
    'video_en_url': '/sawatech_site/static/files/videos/gym_en.mp4',
    'video_ar_url': '/sawatech_site/static/files/videos/gym_ar.mp4',
    'poster_url': '/sawatech_site/static/img/products/gym_poster.jpg',
}


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    gym = env.ref('sawatech_site.product_gym', raise_if_not_found=False)
    if gym:
        gym.write(GYM)
