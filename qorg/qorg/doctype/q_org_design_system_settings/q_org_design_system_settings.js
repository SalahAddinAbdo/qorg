frappe.ui.form.on("Q Org Design System Settings", {
    refresh(frm) {
        frm.set_intro(__("Global colors, shape and typography apply to Desk and web. Login settings only control the login layout and slides."), "blue");
        configure_open_item_queries(frm);
        qorg_render_font_picker(frm);
    },

    font_source(frm) {
        if (frm.doc.font_source === "Google Fonts" && !frm.doc.font_stylesheet_url) {
            frappe.show_alert({message: __("Add the official Google Fonts CSS2 URL and only the weights you need."), indicator: "blue"});
        }
    },

    after_save() {
        localStorage.removeItem("qorg-ui-tokens-v1.2");
        localStorage.removeItem("qorg-ui-tokens-v1.2.1");
        localStorage.removeItem("qorg-theme-runtime-v1.3");
        sessionStorage.removeItem("qorg.desktop.home.v243");
        sessionStorage.removeItem("qorg.desktop.home.v244");
        sessionStorage.removeItem("qorg.desktop.home.v249");
        frappe.show_alert({message: __("Design settings saved. Reloading the interface to apply all values."), indicator: "green"});
        window.setTimeout(() => window.location.reload(), 250);
    },
});

frappe.ui.form.on("Q Org Open Item", {
    resource_type(frm, cdt, cdn) {
        const row = locals[cdt][cdn];
        const keep = {Page: "page", Report: "report", DocType: "reference_doctype"}[row.resource_type];
        ["page", "report", "reference_doctype"].forEach((fieldname) => {
            if (fieldname !== keep) frappe.model.set_value(cdt, cdn, fieldname, null);
        });
        frm.refresh_field("open_items");
    },
});

function configure_open_item_queries(frm) {
    const grid = frm.fields_dict.open_items?.grid;
    if (!grid) return;

    grid.get_field("report").get_query = () => ({filters: {disabled: 0}});
    grid.get_field("reference_doctype").get_query = () => ({filters: {istable: 0}});
}

frappe.ui.form.on("Q Org Desktop Shortcut", {
    action_type(frm, cdt, cdn) {
        const row = locals[cdt][cdn];
        const keep = {
            "New Document": "reference_doctype",
            "Open List": "reference_doctype",
            "Open Page": "page",
            "Open Report": "report",
            "Open Workspace": "workspace",
        }[row.action_type];
        ["reference_doctype", "page", "report", "workspace"].forEach((fieldname) => {
            if (fieldname !== keep) frappe.model.set_value(cdt, cdn, fieldname, null);
        });
        frm.refresh_field("desktop_home_shortcuts");
    },
});

frappe.ui.form.on("Q Org Design System Settings", {
    refresh(frm) {
        const shortcut_grid = frm.fields_dict.desktop_home_shortcuts?.grid;
        if (shortcut_grid) {
            shortcut_grid.get_field("reference_doctype").get_query = () => ({filters: {istable: 0}});
            shortcut_grid.get_field("report").get_query = () => ({filters: {disabled: 0}});
        }
        configure_desktop_metric_grid(frm);
    },
});


function configure_desktop_metric_grid(frm) {
    const grid = frm.fields_dict.desktop_home_metrics?.grid;
    if (!grid) return;
    grid.get_field("doctype_name").get_query = () => ({filters: {istable: 0}});
    grid.get_field("report").get_query = () => ({filters: {disabled: 0}});
}

function desktop_metric_filterable_fields(doctype_name) {
    const meta = frappe.get_meta(doctype_name);
    const excluded = new Set(["Section Break", "Column Break", "Tab Break", "HTML", "Button", "Table", "Table MultiSelect", "Image", "Fold", "Heading"]);
    return [{value: "name", label: __("ID"), description: __("Document ID")}].concat(
        (meta.fields || []).filter((df) => df.fieldname && !excluded.has(df.fieldtype) && !df.hidden)
            .map((df) => ({value: df.fieldname, label: __(df.label || df.fieldname), description: `${df.fieldtype} · ${df.fieldname}`}))
    );
}

function set_desktop_metric_filter_options(frm, cdt, cdn) {
    const row = locals[cdt][cdn];
    if (!row?.doctype_name) return;
    frappe.model.with_doctype(row.doctype_name, () => {
        const options = desktop_metric_filterable_fields(row.doctype_name);
        const grid_row = frm.fields_dict.desktop_home_metrics?.grid?.grid_rows_by_docname?.[cdn];
        ["filter_1_field", "filter_2_field"].forEach((fieldname) => {
            const control = grid_row?.get_field?.(fieldname) || grid_row?.columns?.[fieldname]?.field;
            if (!control) return;
            if (typeof control.set_data === "function") control.set_data(options);
            else { control.df.options = options; control.refresh?.(); }
        });
    });
}

frappe.ui.form.on("Workspace Presentation Metric", {
    doctype_name(frm, cdt, cdn) {
        ["filter_1_field", "filter_1_value", "filter_2_field", "filter_2_value"].forEach((fieldname) => frappe.model.set_value(cdt, cdn, fieldname, ""));
        set_desktop_metric_filter_options(frm, cdt, cdn);
        qorg_dynamic_filter_value.refresh(frm, "desktop_home_metrics", cdt, cdn);
    },
    form_render(frm, cdt, cdn) {
        set_desktop_metric_filter_options(frm, cdt, cdn);
        qorg_dynamic_filter_value.refresh(frm, "desktop_home_metrics", cdt, cdn);
    },
    filter_1_field(frm, cdt, cdn) { qorg_dynamic_filter_value.field_changed(frm, "desktop_home_metrics", cdt, cdn, 1); },
    filter_1_operator(frm, cdt, cdn) { qorg_dynamic_filter_value.refresh(frm, "desktop_home_metrics", cdt, cdn); },
    filter_2_field(frm, cdt, cdn) { qorg_dynamic_filter_value.field_changed(frm, "desktop_home_metrics", cdt, cdn, 2); },
    filter_2_operator(frm, cdt, cdn) { qorg_dynamic_filter_value.refresh(frm, "desktop_home_metrics", cdt, cdn); },
});



// User-friendly font selector. All values are written to existing Design System fields.
function qorg_render_font_picker(frm) {
    const holder = frm.fields_dict.qorg_font_picker?.$wrapper;
    if (!holder || !holder.length) return;
    const tr = (text) => __(text);
    const local = [
        {name:'Almarai', weights:[300,400,700,800], language:'ar'},
        {name:'Noto Sans Arabic', weights:[400,700], language:'ar'},
        {name:'Inter', weights:[400,500,600,700], language:'en'},
        {name:'Arial', weights:[400,700], language:'both'}
    ];
    const current = (value) => String(value || '').split(',')[0].trim().replace(/^['"]|['"]$/g, '');
    const options = (language, selected) => {
        const list = [{name:'', weights:[], language:'both'}, ...local.filter(x => x.language === language || x.language === 'both')];
        if (selected && !list.some(x => x.name === selected)) list.push({name:selected,weights:[],language});
        return list;
    };
    const escape = (s) => frappe.utils.escape_html(String(s ?? ''));
    const ar = current(frm.doc.arabic_font_family), en = current(frm.doc.primary_font_family);
    if (frm.doc.font_source === 'Google Fonts') {
        [ar,en].forEach(name => {
            if (!name) return;
            const existing=local.find(x=>x.name===name);
            if (existing && !['Arial','Almarai','Noto Sans Arabic','Inter'].includes(name)) existing.google=true;
            else if (!existing) local.push({name,weights:[400],language:'both',google:true});
        });
    }
    const select = (language, selected) => options(language, selected).map(x => `<option value="${escape(x.name)}" ${x.name===selected?'selected':''}>${escape(x.name || tr('Use system default'))}</option>`).join('');
    holder.html(`<style>
      .qorg-font-picker .frappe-control[data-fieldtype="Select"] .select-icon,
      .qorg-font-picker .frappe-control[data-fieldtype="Select"].form-group .select-icon {top:8px;}
      .qorg-font-picker .qorg-google-language-control {display:block;flex:0 0 auto;align-self:flex-end;}
      .qorg-font-picker .qorg-google-language-control .form-group {margin:0;}
      .qorg-font-picker .qorg-google-language-control .control-input-wrapper {margin:0;}
      .qorg-font-picker .qorg-google-language-control .control-input {margin:0;}
    </style><section class="qorg-font-picker" style="border:1px solid var(--border-color,#ddd);border-radius:12px;padding:18px;margin:12px 0;background:var(--card-bg,var(--fg-color))">
      <h4>${escape(tr('Easy font selection'))}</h4><p>${escape(tr('Choose a font for each language. Preview changes before saving.'))}</p>
      <div style="display:flex;gap:14px;flex-wrap:wrap">
        <label style="flex:1;min-width:190px">${escape(tr('Arabic font'))}<select class="form-control" data-qorg-font="ar">${select('ar',ar)}</select></label>
        <label style="flex:1;min-width:190px">${escape(tr('English font'))}<select class="form-control" data-qorg-font="en">${select('en',en)}</select></label>
        <label style="flex:1;min-width:160px">${escape(tr('Preview weight'))}<select class="form-control" data-qorg-font="weight"><option value="400">${escape(tr('Regular'))}</option><option value="700">${escape(tr('Bold'))}</option></select></label>
      </div>
      <div class="qorg-font-weight-controls" style="margin-top:14px">
        <h5>${escape(tr('System font weights'))}</h5>
        <p class="text-muted">${escape(tr('These settings affect text throughout QOrg. Preview weight above only changes the sample.'))}</p>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px">
          ${[tr('Regular text'),tr('Medium text'),tr('Semi-bold text'),tr('Bold text')].map((label,i) => `<label>${escape(label)}<select class="form-control" data-qorg-system-weight="${i}"></select></label>`).join('')}
        </div>
      </div><div style="margin-top:12px;display:flex;gap:10px;flex-wrap:wrap;align-items:end">
        <label style="flex:1;min-width:190px">${escape(tr('Add Google Font by family name'))}<input class="form-control" data-qorg-google placeholder="e.g. Cairo, Roboto" maxlength="70"></label>
        <select class="form-control" style="width:auto" data-qorg-google-language><option value="ar">${escape(tr('Arabic'))}</option><option value="en">${escape(tr('English'))}</option></select>
        <button type="button" class="btn btn-default" data-qorg-add>${escape(tr('Add font'))}</button>
        <button type="button" class="btn btn-default" data-qorg-default>${escape(tr('Use Frappe default'))}</button>
      </div><p class="text-muted" style="margin-top:8px">${escape(tr('Google Fonts requires internet access. Existing advanced settings remain available below.'))}</p>
      <div data-qorg-preview style="border:1px solid var(--border-color,#ddd);border-radius:8px;padding:14px;margin-top:12px">
        <p lang="ar" dir="rtl" style="font-size:19px">مرحبًا بكم في نظام إدارة المؤسسة</p><p lang="en" style="font-size:17px">Organization management and daily work</p>
      </div></section>`);
    // Replace only the font picker HTML selects with Frappe Desk controls.
    // This leaves existing data attributes and change handlers intact.
    holder.find('.qorg-font-picker select').each((index, nativeSelect) => {
        const original = $(nativeSelect);
        const choices = [...nativeSelect.options].map(option => ({
            value: option.value, label: option.textContent, selected: option.selected
        }));
        const mount = $('<span class="qorg-font-desk-control"></span>');
        original.replaceWith(mount);
        const control = frappe.ui.form.make_control({
            parent: mount[0],
            df: {fieldtype: 'Select', fieldname: `qorg_font_picker_select_${index}`,
                options: choices.map(item => item.value).join('\n')},
            render_input: true
        });
        const input = control.$input;
        if (!input?.length || !input.is('select')) {
            throw new Error('Frappe Desk Select control unavailable');
        }
        input.empty();
        choices.forEach(item => input.append($('<option>').val(item.value).text(item.label)));
        const chosen = choices.find(item => item.selected);
        if (chosen) input.val(chosen.value);
        [...nativeSelect.attributes].forEach(attribute => {
            if (attribute.name !== 'class' && attribute.name !== 'style')
                input.attr(attribute.name, attribute.value);
        });
        input.addClass('form-control');
        if (input.is('[data-qorg-google-language]')) {
            // Preserve Frappe's control wrapper and event lifecycle; remove only its layout gap.
            mount.addClass('qorg-google-language-control');
        }
    });
    const root = holder.find('.qorg-font-picker');
    const chosen = lang => root.find(`[data-qorg-font="${lang}"]`).val();
    const preview = () => {
        const weight = Number(root.find('[data-qorg-font="weight"]').val()) || 400;
        root.find('[lang="ar"]').css({fontFamily:chosen('ar') ? `"${chosen('ar')}", sans-serif` : '',fontWeight:weight});
        root.find('[lang="en"]').css({fontFamily:chosen('en') ? `"${chosen('en')}", sans-serif` : '',fontWeight:weight});
    };
    // Only offer weights known for the chosen local family. Unknown Google fonts
    // retain safe regular/bold previews until the provider confirms availability.
    const refreshWeights = () => {
        const names = [chosen('ar'), chosen('en')].filter(Boolean);
        const available = new Set([400, 700]);
        names.forEach(name => (local.find(x => x.name === name)?.weights || []).forEach(w => available.add(Number(w))));
        const control = root.find('[data-qorg-font="weight"]');
        const previous = Number(control.val()) || 400;
        control.empty();
        [...available].filter(w => w >= 100 && w <= 900 && w % 100 === 0).sort((a,b) => a-b).forEach(w => {
            const labels = {300:tr('Light'),400:tr('Regular'),500:tr('Medium'),600:tr('Semi Bold'),700:tr('Bold'),800:tr('Extra Bold')};
            control.append($('<option>').val(w).text(labels[w] || String(w)));
        });
        control.val(available.has(previous) ? String(previous) : '400');
        control[0]?.dispatchEvent(new Event('change', {bubbles:false}));
    };
    // Keep the original font_weights storage and its four positional CSS tokens.
    const weightLabels = {300:tr('Light'),400:tr('Regular'),500:tr('Medium'),600:tr('Semi Bold'),700:tr('Bold'),800:tr('Extra Bold'),900:tr('Black')};
    const parseStoredWeights = () => {
        const values = String(frm.doc.font_weights || '400,500,600,700').split(',').map(x => Number(x.trim()));
        return [0,1,2,3].map(i => Number.isInteger(values[i]) && values[i]>=100 && values[i]<=900 && values[i]%100===0 ? values[i] : [400,500,600,700][i]);
    };
    const weightControls = root.find('[data-qorg-system-weight]');
    const renderSystemWeights = () => {
        const saved = parseStoredWeights();
        weightControls.each((_,element) => {
            const control = $(element), index = Number(control.attr('data-qorg-system-weight'));
            control.empty();
            [300,400,500,600,700,800,900].forEach(w => control.append($('<option>').val(w).text(weightLabels[w] || String(w))));
            control.val(String(saved[index]));
        });
    };
    renderSystemWeights();
    weightControls.on('change', async () => {
        const weights = weightControls.toArray().map(el => Number($(el).val()));
        // Values remain explicit, ordered and compatible with the existing CSS token mapping.
        await frm.set_value('font_weights', weights.join(','));
        preview();
    });
    root.find('select').not('[data-qorg-system-weight]').on('change', () => {refreshWeights();preview();});
    refreshWeights();preview();
    // Include fonts registered in QOrg public/fonts without changing saved selections.
    frappe.call({method:'qorg.qorg.doctype.q_org_design_system_settings.q_org_design_system_settings.list_local_fonts'}).then(r => {
        (r.message || []).forEach(f => {
            if (!f || !f.name || f.name === 'Claudion') return;
            if (!local.some(x => x.name === f.name)) local.push(f);
            ['ar','en'].forEach(lang => {
                if (f.language !== lang && f.language !== 'both') return;
                const select = root.find(`[data-qorg-font="${lang}"]`);
                if (!select.find('option').filter((_,o) => o.value === f.name).length) select.append($('<option>').val(f.name).text(f.name));
            });
        });
        refreshWeights();
    }).catch(() => {});
    const remoteFamilies = () => [chosen('ar'), chosen('en')]
        .filter((f, i, all) => f && all.indexOf(f) === i)
        .filter(f => local.some(x => x.name === f && x.google));
    const googleUrl = (families) => 'https://fonts.googleapis.com/css2?' + families.map(f => {
        const item = local.find(x => x.name === f);
        const weights = [...new Set((item.weights || [400]).filter(w => Number.isInteger(w) && w >= 100 && w <= 900))]
            .sort((a,b) => a-b).join(';') || '400';
        return 'family=' + encodeURIComponent(f).replace(/%20/g, '+') + ':wght@' + weights;
    }).join('&') + '&display=swap';
    const apply = async () => {
        const a = chosen('ar'), e = chosen('en');
        if (!a && !e) {
            await frm.set_value('font_source', 'Frappe Default');
            document.getElementById('qorg-font-preview-google')?.remove();
            return;
        }
        await frm.set_value('arabic_font_family', a || 'Noto Sans Arabic, Arial, sans-serif');
        await frm.set_value('primary_font_family', e || 'Inter, Arial, sans-serif');
        const remote = remoteFamilies();
        if (remote.length) {
            const url = googleUrl(remote);
            await frm.set_value('font_stylesheet_url', url);
            await frm.set_value('font_source', 'Google Fonts');
            let link = document.getElementById('qorg-font-preview-google');
            if (!link) { link = document.createElement('link'); link.id = 'qorg-font-preview-google'; link.rel = 'stylesheet'; document.head.appendChild(link); }
            link.href = url;
        } else {
            document.getElementById('qorg-font-preview-google')?.remove();
            await frm.set_value('font_source', 'System Font');
        }
        // Do not alter the original Font Weights, Typography Scale or Rhythm settings.
    };
    root.find('[data-qorg-font="ar"],[data-qorg-font="en"]').on('change',apply);
    root.find('[data-qorg-default]').on('click',() => {root.find('[data-qorg-font="ar"],[data-qorg-font="en"]').val('');frm.set_value('font_source','Frappe Default');document.getElementById('qorg-font-preview-google')?.remove();preview();});
    root.find('[data-qorg-add]').on('click', async () => {
        const family = String(root.find('[data-qorg-google]').val() || '').trim();
        if (!/^[a-zA-Z][a-zA-Z0-9 -]{1,68}$/.test(family)) {
            frappe.msgprint(tr('Enter a valid Google Fonts family name.')); return;
        }
        const button = root.find('[data-qorg-add]');
        button.prop('disabled', true);
        try {
            const response = await frappe.call({
                method:'qorg.qorg.doctype.q_org_design_system_settings.q_org_design_system_settings.validate_google_font_family',
                args:{family}
            });
            const verified = response.message;
            if (!verified?.url || !verified?.family) return;
            const lang = root.find('[data-qorg-google-language]').val();
            const control = root.find(`[data-qorg-font="${lang}"]`);
            if (!control.find('option').filter((_,o) => o.value === verified.family).length)
                control.append($('<option>').val(verified.family).text(verified.family));
            const item = local.find(f => f.name === verified.family);
            if (!item) local.push({name:verified.family,weights:verified.weights || [400],language:lang,google:true});
            else {item.google=true;item.weights=verified.weights || [400];}
            control.val(verified.family);
            // Only one Google stylesheet field exists in the legacy schema.
            // Build a single CSS2 request for all selected remote families.
            const remote = remoteFamilies();
            const url = googleUrl(remote);
            let link = document.getElementById('qorg-font-preview-google');
            if (!link) {link=document.createElement('link');link.id='qorg-font-preview-google';link.rel='stylesheet';document.head.appendChild(link);}
            link.href = url;
            await frm.set_value('font_stylesheet_url',url);
            await frm.set_value('font_source','Google Fonts');
            await apply();refreshWeights();preview();
            frappe.show_alert({message:tr('Font verified. Save settings to apply it.'),indicator:'green'});
        } catch (error) {
            frappe.show_alert({message:tr('Font verification failed. No font settings were changed.'),indicator:'red'});
        } finally {button.prop('disabled',false);}
    });
}
