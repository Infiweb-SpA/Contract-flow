(function () {
    'use strict';

    var SMALL_WORDS = {
        de: 1, del: 1, la: 1, las: 1, los: 1, y: 1, e: 1, en: 1,
        da: 1, das: 1, do: 1, dos: 1, van: 1, von: 1, al: 1, el: 1
    };

    var CAPITALIZE_RE = /^(?:m_)?(?:first_name|last_name|paternal_last_name|maternal_last_name|profession_or_trade|nationality|address|comuna|region|mayor_name|secretary_name)$|^(?:name|position_title|program_name|sub_program|provider_address|provider_comuna|recipient|unit)$/i;

    function resolveType(el) {
        if (!el || el.tagName !== 'INPUT') return null;
        var type = (el.getAttribute('type') || 'text').toLowerCase();
        if (type !== 'text' && type !== 'tel' && type !== 'search') return null;
        var explicit = (el.getAttribute('data-format') || '').toLowerCase();
        if (explicit) return explicit;
        var key = (el.getAttribute('name') || el.id || '').trim();
        if (!key) return null;
        if (/^(?:m_)?rut$|_rut$/i.test(key)) return 'rut';
        if (/^(?:m_)?(?:phone|telefono|celular|whatsapp)$|_(?:phone|telefono)$/i.test(key)) return 'phone';
        if (CAPITALIZE_RE.test(key)) return 'name';
        return null;
    }

    function formatRut(value) {
        var clean = String(value || '').replace(/[^0-9kK]/g, '').toUpperCase();
        if (clean.length > 9) clean = clean.slice(0, 9);
        if (clean.length <= 1) return clean;
        var body = clean.slice(0, -1);
        var dv = clean.slice(-1);
        var grouped = body.replace(/\B(?=(\d{3})+(?!\d))/g, '.');
        return grouped + '-' + dv;
    }

    function applyRut(el) {
        var raw = el.value;
        var caret = el.selectionStart;
        var cleanedLength = raw.replace(/[^0-9kK]/g, '').length;
        var alnumBefore = caret == null ? cleanedLength : (raw.slice(0, caret).match(/[0-9kK]/g) || []).length;
        var formatted = formatRut(raw);
        if (formatted === raw) return;

        el.value = formatted;
        if (caret == null) return;

        var pos;
        if (cleanedLength > 9) {
            pos = formatted.length;
        } else if (alnumBefore === 0) {
            pos = 0;
        } else {
            var seen = 0;
            pos = formatted.length;
            for (var i = 0; i < formatted.length; i++) {
                if (/[0-9kK]/.test(formatted.charAt(i))) {
                    seen++;
                    if (seen === alnumBefore) {
                        pos = i + 1;
                        break;
                    }
                }
            }
        }
        try { el.setSelectionRange(pos, pos); } catch (e) {}
    }

    function formatPhone(value) {
        var raw = String(value || '').replace(/\D/g, '');
        if (!raw) return '';
        if (raw === '5') return '5';
        if (raw === '56') return '+56';
        var d = raw;
        if (d.indexOf('56') === 0 && d.length > 2) d = d.slice(2);
        if (!d) return '';
        if (d.charAt(0) === '9') {
            var rest = d.slice(1, 9);
            return '+569' + (rest ? ' ' + rest : '');
        }
        if (d.charAt(0) === '8' && d.length <= 8) {
            return '+569 ' + d;
        }
        return '+56 ' + d.slice(0, 9);
    }

    function applyPhone(el) {
        var raw = el.value;
        var formatted = formatPhone(raw);
        if (formatted === raw) return;
        el.value = formatted;
        try { el.setSelectionRange(formatted.length, formatted.length); } catch (e) {}
    }

    function titleCase(value) {
        var lower = String(value || '').toLocaleLowerCase('es-CL');
        var wordIndex = 0;
        return lower.replace(/[\p{L}\p{N}]+/gu, function (word) {
            var isFirst = wordIndex === 0;
            wordIndex++;
            if (!isFirst && SMALL_WORDS[word]) return word;
            return word.charAt(0).toLocaleUpperCase('es-CL') + word.slice(1);
        });
    }

    function applyTitle(el) {
        var raw = el.value;
        if (!raw) return;
        var next = titleCase(raw);
        if (next === raw) return;
        var caret = el.selectionStart;
        el.value = next;
        if (caret != null) {
            var pos = Math.min(caret, next.length);
            try { el.setSelectionRange(pos, pos); } catch (e) {}
        }
    }

    function formatElement(el) {
        var kind = resolveType(el);
        if (!kind) return;
        if (kind === 'rut') applyRut(el);
        else if (kind === 'phone') applyPhone(el);
        else if (kind === 'name') applyTitle(el);
    }

    document.addEventListener('input', function (e) {
        if (e.isComposing) return;
        formatElement(e.target);
    }, true);

    document.addEventListener('blur', function (e) {
        formatElement(e.target);
    }, true);

    function init() {
        var inputs = document.querySelectorAll('input');
        for (var i = 0; i < inputs.length; i++) formatElement(inputs[i]);
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
