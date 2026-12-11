/** @odoo-module **/
// Show "/sawatech/..." (e.g. /sawatech/crm-overview) in the address bar instead of "/odoo/..."
import { router, startRouter } from "@web/core/browser/router";

const PREFIX = "sawatech";
const ourPrefix = new RegExp(`^/${PREFIX}(?=/|$)`);
const odooPrefix = /^\/odoo(?=\/|\?|$)/;

const originalStateToUrl = router.stateToUrl;
const originalUrlToState = router.urlToState;

router.stateToUrl = (state) => originalStateToUrl(state).replace(odooPrefix, `/${PREFIX}`);

router.urlToState = (urlObj) => {
    if (ourPrefix.test(urlObj.pathname)) {
        const url = new URL(urlObj.href);
        url.pathname = urlObj.pathname.replace(ourPrefix, "/odoo");
        return originalUrlToState(url);
    }
    return originalUrlToState(urlObj);
};

// Read the current address again with the new rules
startRouter();
