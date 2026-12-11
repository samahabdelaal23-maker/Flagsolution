/** @odoo-module ignore **/
// SAWA — login page: show / hide password button
(function () {
    function init() {
        const pw = document.querySelector(".o_database_list input[type='password']");
        if (!pw || pw.dataset.sawaEye) {
            return;
        }
        pw.dataset.sawaEye = "1";
        const wrap = document.createElement("div");
        wrap.className = "sawa_pw_wrap";
        pw.parentNode.insertBefore(wrap, pw);
        wrap.appendChild(pw);
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "sawa_pw_eye";
        btn.setAttribute("aria-label", "Show password");
        btn.innerHTML = '<i class="fa fa-eye"></i>';
        btn.addEventListener("click", () => {
            const show = pw.type === "password";
            pw.type = show ? "text" : "password";
            btn.innerHTML = show ? '<i class="fa fa-eye-slash"></i>' : '<i class="fa fa-eye"></i>';
            btn.setAttribute("aria-label", show ? "Hide password" : "Show password");
        });
        wrap.appendChild(btn);
    }
    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", init);
    } else {
        init();
    }
})();
