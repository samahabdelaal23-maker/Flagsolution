/** @odoo-module **/
import { Component, useState, onMounted, onWillUnmount } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { user } from "@web/core/user";
import { _t } from "@web/core/l10n/translation";

const { DateTime } = luxon;

export class FlagHome extends Component {
    static template = "flag_theme.FlagHome";
    static props = ["*"];

    setup() {
        this.menuService = useService("menu");
        this.userName = user.name;
        this.state = useState({ search: "", now: DateTime.local() });

        onMounted(() => {
            document.body.classList.add("o_flag_home_open");
            this.timer = setInterval(() => (this.state.now = DateTime.local()), 30000);
        });
        onWillUnmount(() => {
            document.body.classList.remove("o_flag_home_open");
            clearInterval(this.timer);
        });
    }

    get greeting() {
        const h = this.state.now.hour;
        if (h < 12) {
            return _t("Good morning");
        }
        if (h < 18) {
            return _t("Good afternoon");
        }
        return _t("Good evening");
    }

    get dateText() {
        return this.state.now.toLocaleString(DateTime.DATE_HUGE);
    }

    get timeText() {
        return this.state.now.toLocaleString(DateTime.TIME_SIMPLE);
    }

    get apps() {
        const q = this.state.search.trim().toLowerCase();
        return this.menuService
            .getApps()
            .filter((app) => !q || app.name.toLowerCase().includes(q));
    }

    iconSrc(app) {
        if (app.webIconData) {
            const data = app.webIconData;
            if (data.startsWith("data:image")) {
                return data;
            }
            const prefix = data.startsWith("P")
                ? "data:image/svg+xml;base64,"
                : "data:image/png;base64,";
            return prefix + data.replace(/\s/g, "");
        }
        return false;
    }

    openApp(app) {
        this.menuService.selectMenu(app);
    }

    onSearchKeydown(ev) {
        if (ev.key === "Enter" && this.apps.length) {
            this.openApp(this.apps[0]);
        }
    }
}

registry.category("actions").add("flag_home", FlagHome);
