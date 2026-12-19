import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';

import MascotController from '../components/mascot/MascotController.jsx';
import MascotSlot from '../components/mascot/MascotSlot.jsx';
import { Badge } from '../components/ui/Controls.jsx';
import { clearHistory, removeRecord, useHistory } from '../lib/history.js';
import { dateTime, fmt, modelColor, pct } from '../lib/format.js';

/*
 * History: Stitch "care_history", ported to React. Previous individual patient predictions, kept
 * in browser localStorage (lib/history.js). Only summaries are stored: no names, IDs or raw
 * clinical inputs.
 */

const FIELD = 'clay-inset w-full rounded-full bg-light-surface-container-low border border-light-outline-variant px-4 py-2 font-body text-body-md text-light-on-surface focus:border-light-primary focus:ring-2 focus:ring-light-primary/20 focus:outline-none';

const localDay = (iso) => {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? '' : `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
};

function RecordRow({ r, onDelete }) {
  const single = r.type === 'single';
  const positive = single && r.predicted_class === 1;
  return (
    <li className="clay-card bg-light-surface rounded-xl p-4 flex flex-col sm:flex-row sm:items-center gap-3 sm:gap-4">
      <div className={`w-11 h-11 rounded-full flex items-center justify-center shrink-0 ${single ? (positive ? 'bg-light-error-container text-light-on-error-container' : 'bg-success-container text-on-success-container') : 'bg-light-secondary-container text-light-primary'}`}>
        <span className="material-symbols-outlined text-[22px]" aria-hidden="true">{single ? (positive ? 'warning' : 'check_circle') : 'table_view'}</span>
      </div>
      <div className="flex-1 min-w-0 flex flex-col gap-1">
        <div className="flex flex-wrap items-center gap-2">
          <p className="font-headline text-title-md text-light-on-surface">{single ? (r.predicted_class === 1 ? 'Anemia detected' : 'No anemia detected') : 'CSV batch run'}</p>
          <Badge tone="neutral"><span className="w-2 h-2 rounded-full" style={{ background: modelColor(r.model_key) }} />{r.model}</Badge>
        </div>
        <p className="font-body text-body-sm text-light-on-surface-variant">
          {dateTime(r.timestamp)}
          {single
            ? ` · probability ${pct(r.probability, 1)} · threshold ${fmt(r.threshold, 3)}${r.blank_optional_count !== null && r.blank_optional_count !== undefined
              ? (r.blank_optional_count ? ` · ${r.blank_optional_count} of ${r.optional_total} optional fields blank` : ' · all fields entered')
              : r.imputed_count ? ` · ${r.imputed_count} input${r.imputed_count > 1 ? 's' : ''} not recorded` : ''}`
            : ` · ${r.rows} rows · ${r.succeeded} succeeded · ${r.failed} failed · ${r.predicted_anemia} predicted anemia`}
        </p>
      </div>
      {single && (
        <div className="w-full sm:w-40 flex flex-col gap-1 shrink-0" aria-hidden="true">
          <div className="relative h-2.5 rounded-full bg-light-surface-container overflow-visible">
            <div className={`h-full rounded-full ${positive ? 'bg-light-error' : 'bg-success'}`} style={{ width: `${Math.min(r.probability * 100, 100)}%` }} />
            <div className="absolute -top-1 w-0.5 h-4.5 bg-light-on-surface" style={{ left: `${Math.min(r.threshold * 100, 100)}%`, height: 18 }} />
          </div>
        </div>
      )}
      <button type="button" onClick={() => onDelete(r)} aria-label={`Delete record from ${dateTime(r.timestamp)}`}
        className="self-end sm:self-center clay-btn-secondary bg-light-surface text-light-on-surface-variant hover:text-light-error w-10 h-10 rounded-full inline-flex items-center justify-center shrink-0">
        <span className="material-symbols-outlined text-[20px]" aria-hidden="true">delete</span>
      </button>
    </li>
  );
}

export default function HistoryPage() {
  const records = useHistory();
  const [query, setQuery] = useState('');
  const [result, setResult] = useState('all');
  const [model, setModel] = useState('all');
  const [date, setDate] = useState('');
  const [sort, setSort] = useState('newest');
  const [confirmAll, setConfirmAll] = useState(false);
  const [visible, setVisible] = useState(25);

  const models = useMemo(() => [...new Map(records.map((r) => [r.model_key, r.model])).entries()], [records]);
  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    const out = records.filter((r) => {
      if (result === 'anemia' && !(r.type === 'single' && r.predicted_class === 1)) return false;
      if (result === 'no_anemia' && !(r.type === 'single' && r.predicted_class === 0)) return false;
      if (result === 'batch' && r.type !== 'batch') return false;
      if (model !== 'all' && r.model_key !== model) return false;
      if (date && localDay(r.timestamp) !== date) return false;
      if (q && ![r.model, r.model_key, r.predicted_label, dateTime(r.timestamp)].join(' ').toLowerCase().includes(q)) return false;
      return true;
    });
    const by = {
      newest: (a, b) => (b.timestamp ?? '').localeCompare(a.timestamp ?? ''),
      oldest: (a, b) => (a.timestamp ?? '').localeCompare(b.timestamp ?? ''),
      prob_desc: (a, b) => (b.probability ?? -1) - (a.probability ?? -1),
      prob_asc: (a, b) => (a.probability ?? 2) - (b.probability ?? 2),
    }[sort];
    return [...out].sort(by);
  }, [records, query, result, model, date, sort]);

  const filtersActive = query || result !== 'all' || model !== 'all' || date;
  const singles = records.filter((r) => r.type === 'single');

  const onDelete = (r) => removeRecord(r.id);

  return (
    <main className="flex-1 w-full max-w-[1280px] mx-auto px-3 sm:px-6 py-6 flex flex-col gap-6">
      <section className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div className="flex flex-col gap-1.5 min-w-0">
          <h1 className="font-headline text-display-lg-mobile sm:text-display-lg text-light-on-background text-balance">Analysis History</h1>
          <p className="font-body text-body-md text-light-on-surface-variant max-w-prose text-pretty">
            Previous individual patient predictions made in this browser.
          </p>
        </div>
        <MascotSlot slot="history-header" title="CARE Assistant" subtitle={`${records.length} saved record${records.length === 1 ? '' : 's'}`} />
      </section>

      <div role="note" className="clay-subcard bg-light-secondary-container/70 text-light-on-secondary-container rounded-xl px-4 py-3 flex items-start gap-3">
        <span className="material-symbols-outlined text-[22px] shrink-0" aria-hidden="true">lock</span>
        <p className="font-body text-body-md text-pretty">
          Saved in this browser only: date, model, result and probability. No patient names, IDs or clinical inputs are kept.
        </p>
      </div>

      {records.length > 0 && (
        <section aria-label="Filter and search history" className="clay-card bg-light-surface rounded-xl p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3.5 items-end">
          <label className="flex flex-col gap-1 lg:col-span-1">
            <span className="font-headline text-label-sm text-light-on-surface-variant">Search</span>
            <div className="relative flex items-center">
              <span className="material-symbols-outlined absolute left-3.5 text-light-on-surface-variant text-[18px] pointer-events-none" aria-hidden="true">search</span>
              <input id="history-search" type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Model, label or date…" className={`${FIELD} pl-10`} />
            </div>
          </label>
          <label className="flex flex-col gap-1">
            <span className="font-headline text-label-sm text-light-on-surface-variant">Prediction result</span>
            <select id="history-filter-result" value={result} onChange={(e) => setResult(e.target.value)} className={FIELD}>
              <option value="all">All records</option>
              <option value="anemia">Anemia predicted</option>
              <option value="no_anemia">No anemia predicted</option>
            </select>
          </label>
          <label className="flex flex-col gap-1">
            <span className="font-headline text-label-sm text-light-on-surface-variant">Model</span>
            <select id="history-filter-model" value={model} onChange={(e) => setModel(e.target.value)} className={FIELD}>
              <option value="all">All models</option>
              {models.map(([k, n]) => <option key={k} value={k}>{n}</option>)}
            </select>
          </label>
          <label className="flex flex-col gap-1">
            <span className="font-headline text-label-sm text-light-on-surface-variant">Date</span>
            <input id="history-filter-date" type="date" value={date} onChange={(e) => setDate(e.target.value)} className={FIELD} />
          </label>
          <label className="flex flex-col gap-1">
            <span className="font-headline text-label-sm text-light-on-surface-variant">Sort by</span>
            <select id="history-sort" value={sort} onChange={(e) => setSort(e.target.value)} className={FIELD}>
              <option value="newest">Newest first</option>
              <option value="oldest">Oldest first</option>
              <option value="prob_desc">Highest probability</option>
              <option value="prob_asc">Lowest probability</option>
            </select>
          </label>
        </section>
      )}

      <section id="history-content" className="flex-1 flex flex-col gap-4">
        {records.length === 0 ? (
          <article id="history-empty-state" className="clay-card bg-light-surface rounded-xl p-8 sm:p-12 flex flex-col items-center justify-center text-center gap-6">
            <div data-mascot-slot="history-empty" data-mascot-state="sleeping" className="clay-mascot-empty w-44 h-44 rounded-full border border-light-outline-variant/60 overflow-hidden">
              <MascotController state="empty" label="CARE mascot sleeping - no analyses recorded yet" className="w-full h-full" />
            </div>
            <div className="flex flex-col gap-2 max-w-md">
              <h2 className="font-headline text-headline-lg text-light-on-surface text-balance">No Analyses Recorded Yet</h2>
              <p className="font-body text-body-md text-light-on-surface-variant text-pretty">
                Predictions for individual patients made in this browser will appear here.
              </p>
            </div>
            <div className="flex flex-wrap justify-center gap-3">
              <Link to="/manual-entry" className="clay-btn-primary text-light-on-primary rounded-full px-8 py-3.5 inline-flex items-center gap-2 font-headline text-label-lg">
                <span className="material-symbols-outlined text-[20px]" aria-hidden="true">add_circle</span>New prediction
              </Link>
            </div>
          </article>
        ) : (
          <>
            <div className="flex flex-wrap items-center justify-between gap-3 px-1">
              <p id="history-count-label" className="font-body text-body-md text-light-on-surface-variant tabular-nums">
                Showing {Math.min(visible, filtered.length)} of {filtered.length}{filtersActive ? ` matching (${records.length} total)` : ''} ·{' '}
                {singles.length} prediction{singles.length === 1 ? '' : 's'}, {singles.filter((r) => r.predicted_class === 1).length} anemia predicted
              </p>
              <div className="flex flex-wrap items-center gap-2">
                {filtersActive && (
                  <button type="button" onClick={() => { setQuery(''); setResult('all'); setModel('all'); setDate(''); }}
                    className="font-headline text-label-sm text-light-primary hover:underline">Clear filters</button>
                )}
                {confirmAll ? (
                  <span className="inline-flex flex-wrap items-center gap-2 bg-light-error-container text-light-on-error-container rounded-full pl-4 pr-1 py-1">
                    <span className="font-body text-body-sm">Delete all {records.length} records? This cannot be undone.</span>
                    <button type="button" onClick={() => { clearHistory(); setConfirmAll(false); }} className="bg-light-error text-light-on-error rounded-full px-3 py-1 font-headline text-label-sm">Delete all</button>
                    <button type="button" onClick={() => setConfirmAll(false)} className="rounded-full px-3 py-1 font-headline text-label-sm">Cancel</button>
                  </span>
                ) : (
                  <button type="button" id="btn-clear-history" onClick={() => setConfirmAll(true)}
                    className="clay-btn-secondary bg-light-surface text-light-error rounded-full px-4 py-2 inline-flex items-center gap-1.5 font-headline text-label-lg">
                    <span className="material-symbols-outlined text-[18px]" aria-hidden="true">delete_sweep</span>Delete all
                  </button>
                )}
              </div>
            </div>
            {filtered.length === 0 ? (
              <div className="clay-inset bg-light-surface-container-low rounded-xl p-6 text-center font-body text-body-md text-light-on-surface-variant">No records match these filters.</div>
            ) : (
              <ul id="history-list" className="flex flex-col gap-3">
                {filtered.slice(0, visible).map((r) => <RecordRow key={r.id} r={r} onDelete={onDelete} />)}
              </ul>
            )}
            {filtered.length > visible && (
              <button id="btn-load-more-history" type="button" onClick={() => setVisible((v) => v + 25)}
                className="self-center clay-btn-secondary bg-light-surface text-light-primary rounded-full px-5 py-2 font-headline text-label-lg">Load more</button>
            )}
          </>
        )}
      </section>

    </main>
  );
}
