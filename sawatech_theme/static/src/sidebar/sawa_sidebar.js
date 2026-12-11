/** @odoo-module **/
import { Component, useState, onMounted } from "@odoo/owl";
import { useService, useBus } from "@web/core/utils/hooks";
import { browser } from "@web/core/browser/browser";
import { WebClient } from "@web/webclient/webclient";

const COLLAPSE_KEY = "sawa_sidebar_collapsed";

export class SawaSidebar extends Component {
    static template = "sawatech_theme.SawaSidebar";
    static props = {};

    setup() {
        this.menuService = useService("menu");
        this.actionService = useService("action");
        let collapsed = false;
        try {
            collapsed = browser.localStorage.getItem(COLLAPSE_KEY) === "1";
        } catch {
            collapsed = false;
        }
        this.state = useState({ closed: {}, activeId: null, collapsed });

        useBus(this.env.bus, "MENUS:APP-CHANGED", () => this.render());
        useBus(this.env.bus, "ACTION_MANAGER:UI-UPDATED", () => this.render());

        onMounted(() => this.applyCollapsed());
    }

    // ---------- data ----------
    get isHome() {
        const ctrl = this.actionService.currentController;
        return !ctrl || ctrl.action?.tag === "main";
    }
    get currentApp() {
        const app = this.menuService.getCurrentApp();
        if (app) {
            return app;
        }
        // Opened from a direct link: find the app from the current action
        const actionId = this.actionService.currentController?.action?.id;
        if (!actionId) {
            return undefined;
        }
        const menu = this.menuService.getAll().find((m) => m.actionID === actionId);
        return menu ? this.menuService.getMenu(menu.appID) : undefined;
    }
    get apps() {
        return this.menuService.getApps();
    }
    get sections() {
        const app = this.currentApp;
        return app ? this.menuService.getMenuAsTree(app.id).childrenTree || [] : [];
    }
    iconSrc(app) {
        const data = app && app.webIconData;
        if (!data) {
            return false;
        }
        if (data.startsWith("data:image") || data.startsWith("/")) {
            return data;
        }
        const prefix = data.startsWith("P") ? "data:image/svg+xml;base64," : "data:image/png;base64,";
        return prefix + data.replace(/\s/g, "");
    }
    hasChildren(menu) {
        return Boolean(menu.childrenTree && menu.childrenTree.length);
    }
    isOpen(menu) {
        return !this.state.closed[menu.id];
    }

    // ---------- actions ----------
    openHome() {
        this.state.activeId = null;
        this.actionService.doAction("main", { clearBreadcrumbs: true });
    }
    openApp(app) {
        this.state.activeId = null;
        this.menuService.selectMenu(app);
    }
    onMenuClick(menu) {
        if (this.hasChildren(menu) && !menu.actionID) {
            this.state.closed[menu.id] = !this.state.closed[menu.id];
            return;
        }
        this.state.activeId = menu.id;
        this.menuService.selectMenu(menu);
    }
    toggleCollapse() {
        this.state.collapsed = !this.state.collapsed;
        try {
            browser.localStorage.setItem(COLLAPSE_KEY, this.state.collapsed ? "1" : "0");
        } catch {
            // storage not available: keep the state for this page only
        }
        this.applyCollapsed();
    }
    applyCollapsed() {
        document.body.classList.toggle("o_sawa_sb_collapsed", this.state.collapsed);
        document.body.classList.add("o_sawa_has_sidebar");
    }
}

// Put the sidebar inside the web client
WebClient.components = { ...WebClient.components, SawaSidebar };
