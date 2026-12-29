import { useState, useEffect } from "react";
import { createRoot } from "react-dom/client";
import {
  ScanSearch,
  MessagesSquare,
  ChartNoAxesCombined,
  Network,
  Files,
  Plus,
  Upload,
  LogOut,
  Store as Shop,
  Search,
  ChevronRight,
} from "lucide-react";
import {
  call,
  setToken,
  signs,
  type Actor,
  type Store,
  type Brand,
  type Analysis,
  type Page,
  type Job,
  type Insights,
} from "./api";
import { Detail, Tag } from "./detail";
import { lazy, Suspense } from "react";
import { History, Editor, Intake } from "./views";
import { Modal } from "./components/ui/dialog";
import "./style.css";
const Charts = lazy(() => import("./charts"));
const nav = [
  ["Reviews", MessagesSquare],
  ["Insights", ChartNoAxesCombined],
  ["Attributes", Network],
  ["Exports", Files],
] as const;
function Logo() {
  return (
    <div className="logo">
      <ScanSearch />
      ReviewLens <span>AI</span>
    </div>
  );
}
function App() {
  const [actor, login] = useState<Actor | null>(),
    [error, warn] = useState(""),
    [busy, wait] = useState(false);
  const [brands, setBrands] = useState<Brand[]>([]),
    [stores, setStores] = useState<Store[]>([]);
  const [bid, brandId] = useState(""),
    [sid, storeId] = useState("");
  const [view, setView] = useState("Reviews"),
    [mode, setModal] = useState(""),
    [epoch, bump] = useState(0);
  const [reviews, setReviews] = useState<Analysis[]>([]),
    [jobs, setJobs] = useState<Job[]>([]),
    [stats, setInsights] = useState<Insights>();
  const [selected, pick] = useState(""),
    [revisionTarget, setRevisionTarget] = useState<Analysis>(),
    [historic, setHistoric] = useState<Analysis>(),
    [loading, setLoading] = useState(false);
  const [start, setStart] = useState(""),
    [end, setEnd] = useState(""),
    [lang, setLanguage] = useState(""),
    [sign, setSign] = useState(""),
    [attr, setAttribute] = useState(""),
    [search, setSearch] = useState("");
  const brand = brands.find((b) => b.brand_id === bid),
    store = stores.find((s) => s.store_id === sid && s.brand_id === bid);
  const refresh = () => bump((v) => v + 1);
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [view, bid, sid]);

  const clear = () => {
    setSign("");
    setAttribute("");
    setSearch("");
    pick("");
    setHistoric(undefined);
  };
  function reset() {
    clear();
    setStart("");
    setEnd("");
    setLanguage("");
    setReviews([]);
    setJobs([]);
    setInsights(undefined);
    warn("");
    setView("Reviews");
  }
  function run(fn: () => Promise<void>) {
    if (busy) return;
    wait(true);
    warn("");
    fn()
      .catch((e) => warn(String(e.message)))
      .finally(() => wait(false));
  }
  function enter(a: Actor) {
    setToken(a);
    login(a);
  }
  useEffect(() => {
    call<Actor>("session")
      .then(enter)
      .catch(() => login(null));
  }, []);
  useEffect(() => {
    let live = true;
    if (actor)
      call<Page<Brand>>("brands")
        .then((p) => {
          if (live) {
            setBrands(p.items);
            if (!bid) brandId(p.items[0]?.brand_id ?? "");
          }
        })
        .catch((e) => warn(e.message));
    return () => {
      live = false;
    };
  }, [actor, epoch, bid]);
  useEffect(() => {
    let live = true;
    if (bid && actor)
      call<Page<Store>>("stores?brand_id=" + encodeURIComponent(bid))
        .then((p) => {
          if (live) {
            setStores(p.items);
            if (!sid) storeId(p.items[0]?.store_id ?? "");
          }
        })
        .catch((e) => warn(e.message));
    return () => {
      live = false;
    };
  }, [bid, sid, actor, epoch]);
  const query = new URLSearchParams({ brand_id: bid, store_id: sid });
  const scope = query.toString();
  if (start) query.set("start", start);
  if (end) query.set("end", end);
  if (lang) query.set("language", lang);
  if (attr) query.set("attribute", attr);
  if (sign) query.set("sentiment", sign);
  const filter = query.toString();
  useEffect(() => {
    let live = true;
    if (!actor || !bid || !sid) return;
    setLoading(true);
    async function all<setSign>(path: string) {
      const values: setSign[] = [];
      let cursor: number | null = 0;
      while (cursor !== null && live) {
        const p: Page<setSign> = await call(
          path + "&limit=100&cursor=" + cursor,
        );
        values.push(...p.items);
        cursor = p.next_cursor;
      }
      return values;
    }
    Promise.all([
      all<Analysis>("analyses?" + filter),
      all<Job>("jobs?" + scope),
      call<Insights>("insights?" + filter),
    ])
      .then(([r, j, a]) => {
        if (live) {
          setReviews(r);
          setJobs(j);
          setInsights(a);
        }
      })
      .catch((e) => {
        if (live) warn(e.message);
      })
      .finally(() => {
        if (live) setLoading(false);
      });
    return () => {
      live = false;
    };
  }, [actor, bid, sid, scope, filter, epoch]);
  useEffect(() => {
    if (
      jobs.some((j) => ["running", "queued", "retry_wait"].includes(j.status))
    ) {
      const timer = setTimeout(refresh, 4500);
      return () => clearTimeout(timer);
    }
  }, [jobs]);
  const matches = reviews.filter((x) =>
    (x.review_id + " " + x.review_text)
      .toLowerCase()
      .includes(search.toLowerCase()),
  );
  const active =
    historic ?? matches.find((x) => x.analysis_id === selected) ?? matches[0];
  const alert = error && (
    <div role="alert" className="warn">
      {error}{" "}
      <button
        onClick={() => {
          warn("");
          refresh();
        }}
      >
        Refresh
      </button>
    </div>
  );
  if (actor === undefined) return <main role="status">Loading workspace…</main>;
  if (!actor)
    return (
      <main className="login">
        <form
          className="panel"
          onSubmit={(e) => {
            e.preventDefault();
            const f = Object.fromEntries(new FormData(e.currentTarget));
            run(async () => enter(await call<Actor>("session", f)));
          }}
        >
          <Logo />
          <h1>Sign in</h1>
          <p>Access your review intelligence workspace.</p>
          <label>
            Username
            <input required autoComplete="username" name="username" />
          </label>
          <label>
            Password
            <input
              type="password"
              required
              name="password"
              autoComplete="current-password"
            />
          </label>
          {alert}
          <button disabled={busy} className="primary">
            Sign in
          </button>
        </form>
      </main>
    );
  return (
    <>
      <a href="#main" className="skip">
        Skip to content
      </a>
      <aside>
        <Logo />
        <nav>
          {nav.map(([name, Icon]) => (
            <button
              key={name}
              aria-current={view === name ? "page" : undefined}
              onClick={() => {
                setView(name);
                setHistoric(undefined);
                warn("");
              }}
            >
              <Icon size={19} />
              {name}
            </button>
          ))}
        </nav>
        <footer>
          Review intelligence
          <br />
          Sandbox · v1.0
        </footer>
      </aside>
      <div className="workspace">
        <header>
          <div className="line">
            <Shop size={18} />
            <select
              aria-label="Brand"
              disabled={busy}
              value={bid}
              onChange={(e) => {
                reset();
                setStores([]);
                storeId("");
                brandId(e.target.value);
              }}
            >
              {brands.map((b) => (
                <option key={b.brand_id} value={b.brand_id}>
                  {b.brand_name}
                </option>
              ))}
            </select>
            <ChevronRight size={16} />
            <select
              aria-label="Store"
              disabled={busy}
              value={sid}
              onChange={(e) => {
                reset();
                storeId(e.target.value);
              }}
            >
              {stores.map((s) => (
                <option key={s.store_id} value={s.store_id}>
                  {s.business_name}
                </option>
              ))}
            </select>
          </div>
          <div className="line">
            <small>Sandbox · {actor.actor}</small>
            <button
              aria-label="Sign out"
              onClick={() =>
                run(async () => {
                  await call("session", undefined, "DELETE");
                  location.reload();
                })
              }
            >
              <LogOut size={16} />
            </button>
          </div>
        </header>
        <main id="main">
          <div className="row heading">
            <div>
              <h1>{view}</h1>
              <small>
                {store?.business_category} · {store?.business_name}
              </small>
            </div>
            {view === "Reviews" && store && (
              <div className="line">
                <button onClick={() => setModal("Import Excel")}>
                  <Upload size={16} />
                  Import Excel
                </button>
                <button
                  className="primary"
                  onClick={() => setModal("New review")}
                >
                  <Plus size={18} />
                  New review
                </button>
              </div>
            )}
          </div>
          {!mode && alert}
          {["Reviews", "Insights"].includes(view) && (
            <div className="filters panel">
              <label>
                From
                <input
                  type="date"
                  value={start}
                  onChange={(e) => {
                    setHistoric(undefined);
                    pick("");
                    setStart(e.target.value);
                  }}
                />
              </label>
              <label>
                Through
                <input
                  type="date"
                  value={end}
                  min={start}
                  onChange={(e) => {
                    setHistoric(undefined);
                    pick("");
                    setEnd(e.target.value);
                  }}
                />
              </label>
              <label>
                Language
                <select
                  value={lang}
                  onChange={(e) => {
                    setHistoric(undefined);
                    pick("");
                    setLanguage(e.target.value);
                  }}
                >
                  <option value="">All languages</option>
                  {brand?.supported_languages.map((v) => (
                    <option key={v}>{v}</option>
                  ))}
                </select>
              </label>
              {view === "Reviews" && (
                <>
                  <label>
                    Attribute
                    <select
                      value={attr}
                      onChange={(e) => {
                        setHistoric(undefined);
                        pick("");
                        setAttribute(e.target.value);
                      }}
                    >
                      <option value="">All attributes</option>
                      {stats?.attributes.map((v) => (
                        <option key={v.id} value={v.id}>
                          {v.label}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label>
                    {attr ? "Aspect" : "Overall"} sentiment
                    <select
                      value={sign}
                      onChange={(e) => {
                        setHistoric(undefined);
                        pick("");
                        setSign(e.target.value);
                      }}
                    >
                      <option value="">All sentiments</option>
                      {signs.map((s) => (
                        <option key={s}>{s}</option>
                      ))}
                    </select>
                  </label>
                </>
              )}
              <button
                onClick={() => {
                  clear();
                  setStart("");
                  setEnd("");
                  setLanguage("");
                }}
              >
                Reset
              </button>
            </div>
          )}
          <div role="status">
            {loading && !stats ? "Loading results…" : busy ? "Saving…" : ""}
          </div>
          {view === "Reviews" && (
            <div className={"split " + (selected || historic ? "chosen" : "")}>
              <section className="list">
                <div className="row">
                  <h2>Results ({matches.length})</h2>
                  <Search size={17} />
                </div>
                <input
                  aria-label="Search reviews"
                  type="search"
                  placeholder="Search text or ID"
                  value={search}
                  onChange={(e) => {
                    setHistoric(undefined);
                    pick("");
                    setSearch(e.target.value);
                  }}
                />
                {matches.map((x) => (
                  <button
                    key={x.analysis_id}
                    aria-pressed={x === active}
                    onClick={() => {
                      setHistoric(undefined);
                      pick(x.analysis_id);
                    }}
                  >
                    <div className="row">
                      <b>{x.review_id}</b>
                      <Tag sign={x.overall_sentiment} />
                    </div>
                    <p dir="auto" lang={x.language}>
                      {x.review_text}
                    </p>
                    <small>
                      {(x.review_date ?? x.processed_at).slice(0, 10)} ·{" "}
                      {x.attributes.length} attributes · {x.language}
                    </small>
                  </button>
                ))}
                {!matches.length && !loading && (
                  <p>
                    {jobs.length
                      ? "No matching reviews. Reset filters or check Exports."
                      : "Add a review or import a workbook to get started."}
                  </p>
                )}
              </section>
              {active ? (
                <div className="panel evidence">
                  <button
                    className="back"
                    onClick={() => {
                      pick("");
                      setHistoric(undefined);
                    }}
                  >
                    Back to results
                  </button>
                  <Detail key={active.analysis_id} x={active} />
                  {active.source === "manual" && (
                    <button
                      onClick={() => {
                        setRevisionTarget(active);
                        setModal("Revise review");
                      }}
                    >
                      Revise review
                    </button>
                  )}
                </div>
              ) : (
                <section className="panel">
                  <h2>Review evidence</h2>
                  <p>
                    Select a completed review to inspect the original clauses.
                  </p>
                </section>
              )}
            </div>
          )}
          {view === "Insights" &&
            (stats?.total ? (
              <Suspense fallback={<p>Loading chart?</p>}>
                <Charts
                  stats={stats}
                  open={(id, s) => {
                    clear();
                    setAttribute(id);
                    setSign(s ?? "");
                    setView("Reviews");
                  }}
                />
              </Suspense>
            ) : (
              <p>No reviews in this period.</p>
            ))}
          {view === "Attributes" && store && brand && (
            <Editor
              key={scope + store.config_version + brand.config_version}
              store={store}
              brand={brand}
              run={run}
              refresh={refresh}
            />
          )}
          {view === "Exports" &&
            (jobs.length ? (
              <History
                key={scope}
                jobs={jobs}
                run={run}
                refresh={refresh}
                view={(id) =>
                  run(async () => {
                    const a = await call<Analysis>("analyses/" + id);
                    clear();
                    setHistoric(a);
                    setView("Reviews");
                  })
                }
              />
            ) : (
              <p>Completed analyses and import progress appear here.</p>
            ))}
          {mode && store && (
            <Modal
              title={mode}
              close={() => {
                setModal("");
                warn("");
              }}
            >
              {alert}
              <fieldset disabled={busy}>
                <Intake
                  store={store}
                  mode={mode}
                  run={run}
                  original={mode === "Revise review" ? revisionTarget : undefined}
                  done={() => {
                    setModal("");
                    clear();
                    refresh();
                    setView("Exports");
                  }}
                />
              </fieldset>
            </Modal>
          )}
        </main>
      </div>
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
