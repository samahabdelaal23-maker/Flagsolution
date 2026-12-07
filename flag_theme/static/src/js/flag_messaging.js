/** @odoo-module **/
// Remove the vendor name from the prompts shown in the messages menu
import { MessagingMenu } from "@mail/core/public_web/messaging_menu";
import "@mail/core/web/messaging_menu_patch";
import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";

patch(MessagingMenu.prototype, {
    get installationRequest() {
        return { ...super.installationRequest, displayName: _t("Install the app") };
    },
});
