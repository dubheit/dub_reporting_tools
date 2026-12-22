import { Component, onMounted, onWillUnmount, useRef, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { loadJS } from "@web/core/assets";
import { registry } from "@web/core/registry";
import { standardActionServiceProps } from "@web/webclient/actions/action_service";
import { useService } from "@web/core/utils/hooks";

const SDK_URL = "/dub_reporting_superset/static/lib/superset_embedded_sdk/index.js";

export class SupersetDashboard extends Component {
    static template = "dub_reporting_superset.SupersetDashboard";
    static props = { ...standardActionServiceProps };

    setup() {
        this.orm = useService("orm");
        this.mount = useRef("mount");
        this.state = useState({ error: "", loading: true });
        this.dashboardId =
            this.props.action.params?.dashboard_id || this.props.action.context?.active_id;
        this.embedded = null;
        this.destroyed = false;
        onMounted(() => this.load());
        onWillUnmount(() => {
            this.destroyed = true;
            this.embedded?.unmount();
        });
    }

    async load() {
        if (!this.dashboardId) {
            this.state.error = _t("No dashboard to open.");
            this.state.loading = false;
            return;
        }
        try {
            const [config] = await Promise.all([
                this.orm.call("dub.superset.dashboard", "get_embed_config", [this.dashboardId]),
                loadJS(SDK_URL),
            ]);
            if (this.destroyed) {
                return;
            }
            this.embedded = await window.supersetEmbeddedSdk.embedDashboard({
                id: config.uuid,
                supersetDomain: config.domain,
                mountPoint: this.mount.el,
                fetchGuestToken: () =>
                    this.orm.call("dub.superset.dashboard", "get_guest_token", [
                        this.dashboardId,
                    ]),
                dashboardUiConfig: config.ui_config,
                iframeTitle: config.name,
            });
        } catch (error) {
            this.state.error =
                error.data?.message || error.message || _t("The dashboard could not be loaded.");
        }
        this.state.loading = false;
    }
}

registry.category("actions").add("dub_superset_dashboard", SupersetDashboard);
