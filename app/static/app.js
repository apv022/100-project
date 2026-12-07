// Line icons (24x24, stroke). Drawn for this app in an SF Symbols-like style.
const ICONS = {
  home: '<path d="M3 10.5 12 3l9 7.5"/><path d="M5 9.5V20a1 1 0 0 0 1 1h4v-6h4v6h4a1 1 0 0 0 1-1V9.5"/>',
  calendar: '<rect x="3.5" y="5" width="17" height="15.5" rx="3"/><path d="M3.5 10h17M8 3v4M16 3v4"/>',
  pill: '<rect x="2.6" y="8.6" width="18.8" height="6.8" rx="3.4" transform="rotate(-45 12 12)"/><path d="m8.6 8.6 6.8 6.8"/>',
  history: '<path d="M3.5 12a8.5 8.5 0 1 0 2.5-6"/><path d="M3 4v4.5h4.5"/><path d="M12 7.5V12l3 2"/>',
  settings: '<path d="M4 7h10M18 7h2M4 17h4M12 17h8"/><circle cx="16" cy="7" r="2.2"/><circle cx="10" cy="17" r="2.2"/>',
  bell: '<path d="M6 9a6 6 0 0 1 12 0c0 6.5 2.5 8 2.5 8h-17S6 15.5 6 9"/><path d="M10 20.5a2.2 2.2 0 0 0 4 0"/>',
  check: '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  alert: '<path d="M12 3.5 2.8 19.5h18.4z"/><path d="M12 10v4.5M12 17.3v.2"/>',
  chevron: '<path d="m9.5 5.5 6.5 6.5-6.5 6.5"/>',
  back: '<path d="m14.5 5.5-6.5 6.5 6.5 6.5"/>',
  edit: '<path d="M4 20h4L19 9a2.8 2.8 0 0 0-4-4L4 16z"/><path d="m13.5 6.5 4 4"/>',
  camera: '<path d="M4 8.5A2.5 2.5 0 0 1 6.5 6h1.8l1.4-2h4.6l1.4 2h1.8A2.5 2.5 0 0 1 20 8.5v9a2.5 2.5 0 0 1-2.5 2.5h-11A2.5 2.5 0 0 1 4 17.5z"/><circle cx="12" cy="13" r="3.5"/>',
  refill: '<path d="M20 12a8 8 0 0 1-14.2 5"/><path d="M4 12a8 8 0 0 1 14.2-5"/><path d="M18.5 3v4.2h-4.2M5.5 21v-4.2h4.2"/>',
  forward: '<path d="M4 6.5 11 12l-7 5.5zM12.5 6.5l7 5.5-7 5.5z"/>',
  bolt: '<path d="M13 2.5 4.5 13.5H11L10 21.5l8.5-11H12z"/>',
  speaker: '<path d="M4 9.5h3.5L12 5.5v13l-4.5-4H4z"/><path d="M15.5 9a4 4 0 0 1 0 6M18 6.5a7.5 7.5 0 0 1 0 11"/>',
  screen: '<rect x="3" y="5" width="18" height="11" rx="2"/><path d="M7 9.5h6M7 12.5h10M9 20h6M12 16v4"/>',
  chip: '<rect x="6.5" y="6.5" width="11" height="11" rx="2"/><path d="M9.5 3v3.5M14.5 3v3.5M9.5 17.5V21M14.5 17.5V21M3 9.5h3.5M3 14.5h3.5M17.5 9.5H21M17.5 14.5H21"/>',
  trash: '<path d="M4.5 7h15M9.5 7V4.5h5V7M6.5 7l1 13h9l1-13"/>',
  up: '<path d="m6 14.5 6-6 6 6"/>',
  down: '<path d="m6 9.5 6 6 6-6"/>',
  x: '<path d="m6 6 12 12M18 6 6 18"/>',
  drop: '<path d="M12 3.5s6 6.3 6 10.5a6 6 0 0 1-12 0c0-4.2 6-10.5 6-10.5z"/>',
};

function dispenser() {
  return {
    tab: 'home',
    tabs: [['home', 'Home', 'home'], ['schedule', 'Schedule', 'calendar'], ['meds', 'Meds', 'pill'],
           ['history', 'History', 'history'], ['settings', 'Settings', 'settings']],
    titles: { home: 'Today', schedule: 'Schedule', meds: 'Medications', history: 'History', settings: 'Settings', admin: 'Admin' },
    dayNames: ['Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa', 'Su'],
    noteKinds: [['dose', 'Dose ready'], ['reminder', 'Reminder'], ['alarm', 'Alarm'], ['missed', 'Missed'],
                ['refill', 'Refill'], ['empty', 'Empty'], ['error', 'Error'], ['info', 'Picked up']],
    state: { containers: [], schedule: [], pending: [], next: null, busy: null, driver: '', alarm: false,
             unread: 0, latest: [], settings: {}, ocr: false, time_offset: 0, lcd: null, now: null },
    admin: { motors: {} },
    history: [],
    notes: [],
    notesOpen: false,
    settingsForm: {},
    clock: '',
    skew: 0,
    offline: false,
    confirm: null,
    editor: null,
    rx: null,
    refill: null,
    scanning: null,
    scanTarget: null,
    soundOn: false,
    lcdText: ['', ''],
    nudge: 2,
    adminTab: 'demo',
    adminTabs: [['demo', 'Demo', 'forward'], ['motors', 'Motors', 'refill'], ['sensor', 'Sensor', 'drop'],
                ['devices', 'Devices', 'chip'], ['debug', 'Debug', 'bolt']],
    dbg: { diagnostics: [], token: null, password: '', cmd: '', out: null, history: [], hi: -1 },
    beeps: [['dose', 'Dose ready'], ['reminder', 'Reminder'], ['alarm', 'Alarm'], ['error', 'Error'], ['test', 'Test']],
    working: null,
    turnsIn: {},
    sprIn: {},
    degIn: {},
    live: { on: false, last: null, unit: 'pulses', idleHigh: false },
    cal: {},
    scan: null,
    _listening: null,
    installPrompt: null,
    installed: false,
    toast: { text: '', kind: '' },
    _toastTimer: null,
    _seenNotes: null,
    _seenDoses: null,
    _lastAlarmBeep: 0,
    _audio: null,

    init() {
      try { this.soundOn = localStorage.getItem('soundOn') === '1'; } catch (e) { /* private mode */ }
      // installable app (PWA): needs HTTPS (tailscale serve) or localhost
      if ('serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js').catch(() => {});
      this.installed = window.matchMedia('(display-mode: standalone)').matches || navigator.standalone === true;
      window.addEventListener('beforeinstallprompt', e => { e.preventDefault(); this.installPrompt = e; });
      window.addEventListener('appinstalled', () => { this.installed = true; this.installPrompt = null; });
      const tick = () => {
        // the Pi's time (what doses go by); blank until the Pi has answered, so the
        // phone's own clock never flashes up first
        this.clock = this.state.now ? this.appNow().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : '';
      };
      tick();
      setInterval(tick, 1000);
      this.refresh();
      setInterval(() => this.refresh(), 3000);
    },

    // The app's time comes from the Pi (it may be running ahead in demo mode).
    appNow() { return new Date(Date.now() + this.skew); },

    icon(name) {
      return '<svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" ' +
        'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + (ICONS[name] || '') + '</svg>';
    },

    async api(method, url, body) {
      const opts = { method, headers: { 'X-PillPal': '1' } };
      if (body instanceof FormData) opts.body = body;
      else if (body !== undefined) {
        opts.headers['Content-Type'] = 'application/json';
        opts.body = JSON.stringify(body);
      }
      const r = await fetch(url, opts);
      let data = null;
      try { data = await r.json(); } catch (e) { /* empty body */ }
      return { ok: r.ok, status: r.status, data };
    },
    post(url, body) { return this.api('POST', url, body); },

    async refresh() {
      try {
        const r = await this.api('GET', '/api/state');
        if (!r.ok) throw new Error('state');
        const first = !this.state.driver;
        this.state = r.data;
        this.skew = new Date(r.data.now).getTime() - Date.now();
        this.clock = this.appNow().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
        if (first) this.settingsForm = { ...r.data.settings };
        this.react(first);
        if (this.tab === 'history') {
          const h = await this.api('GET', '/api/history');
          if (h.ok) this.history = h.data;
        }
        if (this.tab === 'admin') {
          const a = await this.api('GET', '/api/admin/status');
          if (a.ok) this.admin = a.data;
        }
        this.offline = false;
      } catch (e) {
        this.offline = true;
      }
    },

    // sounds + browser notifications for things that happened since last poll
    react(first) {
      const doseIds = this.state.pending.map(d => d.id);
      if (!first && doseIds.some(id => !this._seenDoses.includes(id))) this.beep('dose');
      this._seenDoses = doseIds;
      if (this.state.alarm && Date.now() - this._lastAlarmBeep > 15000) {
        this._lastAlarmBeep = Date.now();
        this.beep('alarm');
      }
      const ids = this.state.latest.map(n => n.id);
      if (!first && 'Notification' in window && Notification.permission === 'granted') {
        for (const n of this.state.latest) {
          if (!n.read && !this._seenNotes.includes(n.id)) {
            try { new Notification(n.title, { body: n.message, tag: n.id }); } catch (e) { /* not allowed here */ }
          }
        }
      }
      this._seenNotes = ids;
    },

    beep(kind) {
      if (!this.soundOn) return;
      try {
        this._audio = this._audio || new (window.AudioContext || window.webkitAudioContext)();
        const ctx = this._audio;
        const n = kind === 'alarm' ? 6 : 3;
        for (let i = 0; i < n; i++) {
          const o = ctx.createOscillator(), g = ctx.createGain();
          o.frequency.value = kind === 'alarm' ? (i % 2 ? 660 : 990) : 880;
          o.connect(g); g.connect(ctx.destination);
          const t = ctx.currentTime + i * 0.3;
          g.gain.setValueAtTime(0.25, t);
          g.gain.setValueAtTime(0, t + 0.18);
          o.start(t); o.stop(t + 0.2);
        }
      } catch (e) { /* no audio */ }
    },

    go(t) { this.tab = t; if (t !== 'admin') this.live.on = false; window.scrollTo({ top: 0 }); this.refresh(); },
    title() { return this.titles[this.tab] || ''; },
    dateLine() { return this.appNow().toLocaleDateString([], { weekday: 'short', month: 'short', day: 'numeric' }); },
    statusText() {
      if (this.offline) return 'Offline';
      if (this.state.alarm) return 'Take pills';
      if (this.state.busy === 'admin') return 'Testing';
      if (this.state.busy) return 'Dispensing';
      return 'Ready';
    },
    statusClass() {
      return this.offline || this.state.alarm ? 'bad' : this.state.busy ? 'busy' : 'ok';
    },
    offsetText() {
      const m = Math.round((this.state.time_offset || 0) / 60);
      if (m < 60) return '+' + m + 'm';
      const h = Math.floor(m / 60), r = m % 60;
      return '+' + h + 'h' + (r ? ' ' + r + 'm' : '');
    },

    container(id) { return this.state.containers.find(c => c.id === id); },
    color(id) { const c = this.container(id); return c ? c.color : '#888'; },
    label(id) { const c = this.container(id); return c ? c.label : id; },
    pct(c) { return Math.max(0, Math.min(100, Math.round(100 * c.remaining / Math.max(1, c.rx.quantity)))); },
    urgent() {
      return this.state.latest.find(n => !n.read && ['alarm', 'missed', 'empty', 'error'].includes(n.kind));
    },

    say(text, kind) {
      this.toast = { text, kind: kind || '' };
      clearTimeout(this._toastTimer);
      this._toastTimer = setTimeout(() => (this.toast.text = ''), 3500);
    },
    fail(r, fallback) { this.say((r.data && (r.data.error || r.data.message)) || fallback, 'bad'); },

    ask(title, text, ok, action) { this.confirm = { title, text, ok, action }; },
    confirmOk() { const a = this.confirm.action; this.confirm = null; a(); },

    // ---- dispensing + doses
    async dispense(id) {
      this.state.busy = id;
      const r = await this.post('/api/dispense', { pill: id });
      let msg = r.data ? r.data.message : 'Request failed';
      if (r.ok && r.data.checked === 'confirmed') msg = msg.replace('dispensed.', 'dropped, sensor confirmed.');
      this.say(msg, r.ok ? (r.data.checked === 'unchecked' && this.state.driver !== 'sim' ? '' : 'ok') : 'bad');
      this.refresh();
    },
    async doseAction(d, action) {
      const r = await this.post('/api/doses/' + d.id + '/' + action);
      if (r.ok) this.say(action === 'taken' ? 'Great, logged as taken.' : 'Dose skipped.', 'ok');
      else this.fail(r, 'Could not update');
      this.refresh();
    },

    // ---- schedule
    async toggle(e) { await this.api('PUT', '/api/schedule/' + e.id, { enabled: !e.enabled }); this.refresh(); },
    async remove(e) { await this.api('DELETE', '/api/schedule/' + e.id); this.refresh(); },
    openEditor(e) {
      if (e) {
        const [h, m] = e.time.split(':').map(Number);
        this.editor = { id: e.id, h, m, pill: e.pill, qty: e.qty, days: [...e.days] };
      } else {
        const c = this.state.containers[0];
        this.editor = { id: null, h: 8, m: 0, pill: c.id, qty: c.rx.dose_qty, days: [0, 1, 2, 3, 4, 5, 6] };
      }
    },
    step(part, d) {
      if (part === 'h') this.editor.h = (this.editor.h + d + 24) % 24;
      else this.editor.m = (this.editor.m + d + 60) % 60;
    },
    toggleDay(i) {
      const days = this.editor.days;
      this.editor.days = days.includes(i) ? days.filter(x => x !== i) : [...days, i].sort();
    },
    pad(n) { return String(n).padStart(2, '0'); },
    async saveEditor() {
      const e = this.editor;
      const body = { time: this.pad(e.h) + ':' + this.pad(e.m), pill: e.pill, qty: e.qty, days: e.days };
      const r = e.id ? await this.api('PUT', '/api/schedule/' + e.id, body) : await this.post('/api/schedule', body);
      if (!r.ok) return this.fail(r, 'Could not save');
      this.editor = null;
      this.refresh();
    },
    daysText(days) {
      if (days.length === 7) return 'Every day';
      if (days.join() === '0,1,2,3,4') return 'Weekdays';
      if (days.join() === '5,6') return 'Weekends';
      return days.map(d => this.dayNames[d]).join(' ');
    },

    // ---- prescriptions
    openRx(c, scan) {
      this.rx = { id: c.id, f: { ...c.rx }, scan: scan || null, applyTimes: !!(scan && scan.times.length) };
      if (scan) {
        Object.assign(this.rx.f, scan.fields);
        if (scan.fields.quantity !== undefined && !('remaining' in scan.fields)) this.rx.f.remaining = scan.fields.quantity;
      }
    },
    async saveRx() {
      const { id, f, scan, applyTimes } = this.rx;
      const body = {};
      for (const k of ['name', 'strength', 'instructions', 'rx_number', 'prescriber', 'pharmacy', 'filled_on']) body[k] = f[k] || '';
      for (const k of ['dose_qty', 'quantity', 'remaining', 'refills_left']) body[k] = Number(f[k]) || 0;
      const r = await this.api('PUT', '/api/prescriptions/' + id, body);
      if (!r.ok) return this.fail(r, 'Could not save');
      if (scan && applyTimes && scan.times.length) {
        const s = await this.post('/api/prescriptions/' + id + '/schedule', { times: scan.times, qty: body.dose_qty });
        if (!s.ok) return this.fail(s, 'Saved, but the schedule could not be set');
      }
      this.rx = null;
      this.say('Prescription saved', 'ok');
      this.refresh();
    },
    async adjust(c, delta) {
      const r = await this.post('/api/prescriptions/' + c.id + '/adjust', { delta });
      if (!r.ok) this.fail(r, 'Could not save');
      this.refresh();
    },
    openRefill(c) {
      this.refill = { id: c.id, label: c.label, count: c.rx.quantity, refills_left: c.rx.refills_left,
                      use_refill: c.rx.refills_left > 0 };
    },
    async saveRefill() {
      const f = this.refill;
      const r = await this.post('/api/prescriptions/' + f.id + '/refill',
        { count: Number(f.count) || 0, use_refill: !!f.use_refill });
      if (!r.ok) return this.fail(r, 'Could not refill');
      this.refill = null;
      this.say('Refilled', 'ok');
      this.refresh();
    },

    // ---- label scanning
    pickImage(c) { this.scanTarget = c; this.$refs.file.value = ''; this.$refs.file.click(); },
    async scanPicked(ev) {
      const file = ev.target.files[0];
      const c = this.scanTarget;
      if (!file || !c) return;
      this.scanning = c.id;
      try {
        const fd = new FormData();
        fd.append('image', await this.shrink(file), 'label.jpg');
        const r = await this.post('/api/scan', fd);
        if (!r.ok) return this.fail(r, 'Could not read the label');
        this.openRx(c, r.data);
      } catch (e) {
        this.say('Upload failed', 'bad');
      } finally {
        this.scanning = null;
      }
    },
    async shrink(file, max = 2000) {
      // Phone photos are huge; a smaller image makes OCR on the Pi much faster.
      try {
        const img = await createImageBitmap(file);
        const s = Math.min(1, max / Math.max(img.width, img.height));
        const cv = document.createElement('canvas');
        cv.width = Math.round(img.width * s);
        cv.height = Math.round(img.height * s);
        cv.getContext('2d').drawImage(img, 0, 0, cv.width, cv.height);
        return await new Promise(res => cv.toBlob(b => res(b || file), 'image/jpeg', 0.92));
      } catch (e) {
        return file;
      }
    },

    // ---- notifications + settings
    async openNotes() {
      const r = await this.api('GET', '/api/notifications');
      this.notes = r.ok ? r.data : [];
      this.notesOpen = true;
      await this.post('/api/notifications/read');
      this.refresh();
    },
    async saveSettings() {
      const r = await this.api('PUT', '/api/settings', this.settingsForm);
      if (!r.ok) return this.fail(r, 'Could not save');
      this.settingsForm = { ...r.data };
      this.say('Settings saved', 'ok');
      this.refresh();
    },
    saveLocal() {
      try { localStorage.setItem('soundOn', this.soundOn ? '1' : '0'); } catch (e) { /* ignore */ }
      if (this.soundOn) this.beep('dose');
    },
    noteButton() {
      if (!('Notification' in window)) return 'Pop-ups not supported in this browser';
      return { granted: 'Pop-up notifications are on', denied: 'Pop-ups blocked in browser settings' }[Notification.permission]
        || 'Turn on pop-up notifications';
    },
    async enableBrowserNotes() {
      if (!('Notification' in window)) return;
      await Notification.requestPermission();
      this.state = { ...this.state };   // re-render the button text
    },

    // ---- admin / demo panel
    later() { setTimeout(() => this.refresh(), 800); },
    async skip(minutes) {
      const r = await this.post('/api/admin/time', { minutes });
      if (!r.ok) return this.fail(r, 'Could not change the time');
      this.say(r.data.note || 'Skipped ahead ' + minutes + ' min', 'ok');
      this.later();
      this.refresh();
    },
    async skipNext() {
      const r = await this.post('/api/admin/time', { next_dose: true });
      if (!r.ok) return this.fail(r, 'Nothing scheduled');
      this.say('Jumped to the next dose', 'ok');
      setTimeout(() => this.refresh(), 1500);
      this.refresh();
    },
    async resetTime() {
      await this.post('/api/admin/time', { reset: true });
      this.say('Back to real time', 'ok');
      this.refresh();
    },
    async fakeDrop(c) {
      const r = await this.post('/api/admin/drop', { pill: c.id, qty: c.rx.dose_qty || 1 });
      if (!r.ok) return this.fail(r, 'Could not fake the drop');
      this.say('Pill drop: ' + c.label + ' is in the cup', 'ok');
      this.later();
      this.refresh();
    },
    async fakePickup() {
      const r = await this.post('/api/admin/pickup');
      if (!r.ok) return this.fail(r, 'Nothing waiting');
      this.say('Cup picked up: dose taken', 'ok');
      this.later();
      this.refresh();
    },
    async fakeNote(kind) {
      const r = await this.post('/api/admin/notify', { kind });
      if (!r.ok) return this.fail(r, 'Could not send');
      this.say('Notification sent', 'ok');
      this.refresh();
    },
    async buzz(action) {
      const r = await this.post('/api/admin/buzzer', { action });
      if (!r.ok) return this.fail(r, 'Buzzer problem');
      this.beep(action === 'alarm' ? 'alarm' : 'dose');
      this.say(action === 'alarm' ? 'Alarm for 5 seconds' : 'Beep', 'ok');
    },
    async setOverride(on) {
      const r = await this.api('PUT', '/api/settings', { drop_override: on });
      if (!r.ok) return this.fail(r, 'Could not save');
      this.say(on ? 'Pills count even without the sensor' : 'Drop sensor decides again', 'ok');
      this.refresh();
    },
    async lcdShow() {
      const r = await this.post('/api/admin/lcd', { line1: this.lcdText[0], line2: this.lcdText[1] });
      if (!r.ok) return this.fail(r, 'Could not show');
      this.say('On the LCD for 8 seconds', 'ok');
      this.later();
      this.refresh();
    },
    async clearDemo() {
      await this.post('/api/admin/clear');
      this.say('Demo data cleared', 'ok');
      this.refresh();
    },
    lcdLine(i) {
      const l = this.state.lcd && this.state.lcd.lines ? this.state.lcd.lines[i] || '' : '';
      return (l + ' '.repeat(16)).slice(0, 16);
    },
    lcdStatus() {
      const l = this.admin.lcd || this.state.lcd;
      if (!l || !l.enabled) return 'Preview';
      return l.connected ? 'Connected' : 'Not found';
    },
    onOff(v) { return v ? 'On' : 'Off'; },
    async installApp() {
      if (!this.installPrompt) return;
      this.installPrompt.prompt();
      await this.installPrompt.userChoice;
      this.installPrompt = null;
    },
    installText() {
      if (this.installed) return 'Installed on this phone';
      if (this.installPrompt) return 'Install it as an app on this phone';
      if (!window.isSecureContext) return 'Open it through the Tailscale https:// address to install';
      return /iphone|ipad/i.test(navigator.userAgent) ? 'Add it to your Home Screen (below)' : 'Use the browser menu: Install app / Add to Home screen';
    },
    showIosHint() { return !this.installed && /iphone|ipad/i.test(navigator.userAgent); },

    // ---- admin tools (everything tools/hw_test.py does)
    openAdminTab(t) {
      if (t !== 'sensor') this.live.on = false;
      this.adminTab = t;
      if (t === 'sensor') this.calStep('state', true);
      if (t === 'debug') this.loadDebug();
      if (t === 'motors') {
        for (const [id, m] of Object.entries(this.admin.motors || {})) {
          if (this.sprIn[id] === undefined && m.seconds_per_rev) this.sprIn[id] = m.seconds_per_rev;
          if (this.degIn[id] === undefined) this.degIn[id] = m.degrees;
        }
      }
    },
    async hw(body, okMsg) {
      await this.stopListen();
      this.working = body.action;
      try {
        const r = await this.post('/api/admin/hw', body);
        if (!r.ok) { this.fail(r, 'Hardware problem'); return null; }
        if (okMsg) this.say(okMsg, 'ok');
        return r.data;
      } finally {
        this.working = null;
        this.refresh();
      }
    },
    jog(c, deg, reverse) { this.hw({ action: 'jog', pill: c.id, degrees: deg, reverse }); },
    measure(c) { this.hw({ action: 'measure', pill: c.id, seconds: 2 }, 'Ran 2 s: count the turns, type them, Save'); },
    async saveTurns(c) {
      const t = Number(this.turnsIn[c.id]);
      if (!t || t <= 0) return this.say('Type how many turns it made in 2 s', 'bad');
      this.sprIn[c.id] = +(2 / t).toFixed(3);
      await this.setMotor(c, { seconds_per_rev: 2 / t });
    },
    async setMotor(c, body) {
      body = body || {};
      if (!('seconds_per_rev' in body) && this.sprIn[c.id]) body.seconds_per_rev = Number(this.sprIn[c.id]);
      if (this.degIn[c.id]) body.degrees = Number(this.degIn[c.id]);
      const r = await this.post('/api/admin/motor', { pill: c.id, action: 'set', ...body });
      if (!r.ok) return this.fail(r, 'Could not save');
      this.say('Saved: ' + r.data.degrees + '° per pill, ' + r.data.seconds_per_rev + ' s per turn', 'ok');
      this.refresh();
    },
    stepTest(c) { this.hw({ action: 'step', pill: c.id, n: 3 }, '3 turns done: it should be back on the line'); },
    async testDrop(c) {
      const d = await this.hw({ action: 'test_drop', pill: c.id });
      if (!d) return;
      if (d.detected === true) this.say('Pill detected ✓', 'ok');
      else if (d.detected === false) this.say('No pill detected', 'bad');
      else this.say('Turned, but the drop check is off: calibrate it above', 'bad');
    },
    meterPct() {
      const v = this.live.last || 0;
      return Math.min(100, Math.round(100 * v / (this.live.unit === 'V' ? 1.5 : 20)));
    },
    async toggleListen() {
      if (this.live.on) return this.stopListen();
      this.live.on = true;
      this._listening = (async () => {
        while (this.live.on && this.tab === 'admin' && this.adminTab === 'sensor') {
          const r = await this.post('/api/admin/sensor', { step: 'listen', seconds: 1 });
          if (!r.ok) { this.fail(r, 'Sensor problem'); break; }
          this.live.last = r.data.value;
          this.live.unit = r.data.unit;
          this.live.idleHigh = !!r.data.idle_high;
          await new Promise(res => setTimeout(res, 250));   // a gap, so doses and other jobs get a turn
        }
        this.live.on = false;
      })();
    },
    // Stop the live meter and wait for its last listen to finish (it holds the hardware).
    async stopListen() {
      this.live.on = false;
      if (this._listening) { await this._listening; this._listening = null; }
    },
    async calStep(step, quiet) {
      await this.stopListen();
      this.working = step;
      try {
        const r = await this.post('/api/admin/sensor', { step });
        if (!r.ok) return this.fail(r, 'Sensor problem');
        this.cal = r.data;
        if (!quiet && step === 'drop') this.say('Drop recorded: ' + r.data.drops[r.data.drops.length - 1], 'ok');
      } finally {
        this.working = null;
      }
    },
    async calSave() {
      await this.stopListen();
      const r = await this.post('/api/admin/sensor', { step: 'save' });
      if (!r.ok) return this.fail(r, 'Could not save');
      this.cal = r.data.state;
      this.say(r.data.active ? 'Saved: the drop check is on' : 'Saved', 'ok');
      this.refresh();
    },
    calText() {
      const v = this.cal.suggestion.save;
      return v.min_pulses !== undefined ? 'A pill = ' + v.min_pulses + '+ knocks' : 'A pill = a jump over ' + v.threshold + ' V';
    },
    savedCalText() {
      const v = this.admin.drop_cal;
      if (!v) return '';
      return v.min_pulses !== undefined ? 'a pill = ' + v.min_pulses + '+ knocks' : 'threshold ' + v.threshold + ' V';
    },
    beepPattern(p) { this.hw({ action: 'beep', pattern: p }); this.beep(p === 'alarm' ? 'alarm' : 'dose'); },
    async i2cScan() { this.scan = await this.hw({ action: 'i2c_scan' }); },

    // ---- admin: debug (diagnostics + shell)
    async loadDebug() {
      try { this.dbg.token = sessionStorage.getItem('pillpalShell'); } catch (e) { /* ignore */ }
      try { this.dbg.history = JSON.parse(localStorage.getItem('pillpalShellHist') || '[]'); } catch (e) { /* ignore */ }
      const r = await this.api('GET', '/api/admin/debug');
      if (r.ok) Object.assign(this.dbg, r.data);
    },
    async diag(name) {
      this.working = 'diag';
      try {
        const r = await this.post('/api/admin/debug', { diagnostic: name });
        if (!r.ok) return this.fail(r, 'Could not run it');
        this.dbg.out = r.data;
      } finally { this.working = null; }
    },
    async unlockShell() {
      this.working = 'unlock';
      try {
        const r = await this.post('/api/admin/debug', { password: this.dbg.password });
        this.dbg.password = '';
        if (!r.ok) return this.fail(r, 'Wrong password');
        this.dbg.token = r.data.token;
        try { sessionStorage.setItem('pillpalShell', r.data.token); } catch (e) { /* ignore */ }
        this.say('Shell unlocked', 'ok');
      } finally { this.working = null; }
    },
    async runShell() {
      const cmd = (this.dbg.cmd || '').trim();
      if (!cmd) return;
      this.working = 'shell';
      try {
        const r = await this.post('/api/admin/debug', { cmd, token: this.dbg.token });
        if (r.status === 403 || (!r.ok && r.data && /Locked/.test(r.data.error || ''))) { this.dbg.token = null; return this.fail(r, 'Locked'); }
        if (!r.ok) return this.fail(r, 'Could not run it');
        this.dbg.out = { title: '$ ' + cmd, ...r.data };
        this.dbg.history = [cmd, ...this.dbg.history.filter(h => h !== cmd)].slice(0, 20);
        this.dbg.hi = -1;
        this.dbg.cmd = '';
        try { localStorage.setItem('pillpalShellHist', JSON.stringify(this.dbg.history)); } catch (e) { /* ignore */ }
      } finally { this.working = null; }
    },
    async appAction(what) {
      this.working = what;
      try {
        const r = await this.post('/api/admin/debug', { [what]: true, token: this.dbg.token });
        if (!r.ok) { if (r.status === 403) this.dbg.token = null; return this.fail(r, 'Could not ' + what); }
        this.dbg.out = r.data;
        if (r.data.restarting) {
          this.dbg.token = null;
          try { sessionStorage.removeItem('pillpalShell'); } catch (e) { /* ignore */ }
          this.say('Restarting: the page reloads by itself', 'ok');
          setTimeout(() => location.reload(), 9000);
        }
      } finally { this.working = null; }
    },
    histStep(d) {
      const h = this.dbg.history;
      if (!h.length) return;
      this.dbg.hi = Math.max(-1, Math.min(h.length - 1, this.dbg.hi + d));
      this.dbg.cmd = this.dbg.hi < 0 ? '' : h[this.dbg.hi];
    },
    async lockShell() {
      await this.post('/api/admin/debug', { lock: true, token: this.dbg.token });
      this.dbg.token = null;
      try { sessionStorage.removeItem('pillpalShell'); } catch (e) { /* ignore */ }
    },
    motorText(id) {
      const m = (this.admin.motors || {})[id];
      if (!m) return '';
      if (!m.seconds_per_rev) return 'not calibrated';
      let t = m.degrees + '° · ' + m.seconds_per_rev.toFixed(3) + ' s/turn';
      if (m.last_run) t += ' · last ran ' + m.last_run[1].toFixed(2) + ' s';
      return t;
    },
    async motor(c, action) {
      await this.stopListen();
      const r = await this.post('/api/admin/motor', { pill: c.id, action, pct: this.nudge });
      if (!r.ok) return this.fail(r, 'Motor problem');
      this.say(action === 'turn' ? r.data.message
        : (action === 'longer' ? 'Longer' : 'Shorter') + ' by ' + this.nudge + '%: now ' + r.data.seconds_per_rev.toFixed(3) + ' s/turn', 'ok');
      this.refresh();
    },

    // ---- formatting
    nextLabel() {
      const at = new Date(this.state.next.at), now = this.appNow();
      const days = Math.round((new Date(at.toDateString()) - new Date(now.toDateString())) / 86400000);
      return days === 0 ? 'Today' : days === 1 ? 'Tomorrow' : at.toLocaleDateString([], { weekday: 'long' });
    },
    countdown() {
      if (!this.state.next) return '';
      const mins = Math.round((new Date(this.state.next.at) - this.appNow()) / 60000);
      if (mins <= 0) return 'now';
      if (mins < 60) return 'in ' + mins + ' min';
      const h = Math.floor(mins / 60), m = mins % 60;
      return 'in ' + h + ' h' + (m ? ' ' + m + ' min' : '');
    },
    fmt(ts) {
      const d = new Date(ts);
      return d.toLocaleDateString([], { month: 'short', day: 'numeric' }) + ' · ' +
        d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    },
    statusLabel(h) {
      const t = { ok: h.source === 'schedule' ? 'Dropped' : h.source === 'admin' ? 'Dropped (demo)' : 'Dispensed',
                  empty: 'Empty', no_pill: 'Nothing came out', error: 'Hardware error', taken: 'Taken',
                  skipped: 'Skipped', not_taken: 'Not taken' };
      const how = h.status === 'taken' && h.source === 'pickup' ? ' · picked up' : '';
      return (t[h.status] || h.status) + how + (h.qty > 1 ? ' ×' + h.qty : '');
    },
    histIcon(h) {
      return { ok: 'drop', taken: 'check', skipped: 'forward', not_taken: 'x', no_pill: 'alert', error: 'alert', empty: 'alert' }[h.status] || 'pill';
    },
    noteIcon(kind) {
      return { dose: 'pill', reminder: 'bell', alarm: 'speaker', missed: 'x', refill: 'refill', empty: 'alert', error: 'alert', info: 'check' }[kind] || 'bell';
    },
  };
}
