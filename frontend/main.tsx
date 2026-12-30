import { reviewDate } from "./dates";
import { useState, useEffect } from "react";
import { createRoot } from "react-dom/client";
import {
  MessagesSquare,
  ChartNoAxesCombined,
  Network,
  Files,
  Plus,
  Upload,
  LogOut,
  Store as Shop,
  Search,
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
import { Detail, Tag, Rating, languageName } from "./detail";
import { lazy, Suspense } from "react";
import { History, Editor, Intake, OriginFilter } from "./views";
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
      <img src="/reviewlens.svg" width="36" height="36" alt="" />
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
    [origin, setOrigin] = useState(""),
    [lang, setLanguage] = useState(""),
    [sign, setSign] = useState(""),
    [attr, setAttribute] = useState(""),
    [search, setSearch] = useState("");
  const [categories, setCategories] = useState<Record<string, string>>({});
  useEffect(() => {
    let active = true;
    for (const { brand_id } of brands) {
      call<Page<Store>>("stores?brand_id=" + encodeURIComponent(brand_id))
        .then(({ items }) => {
          const label = [
            ...new Set(items.map((store) => store.business_category)),
          ].join(", ");
          if (active)
            setCategories((current) => ({ ...current, [brand_id]: label }));
        })
        .catch(() => {}); // Keep the brand selectable if its category is unavailable.
    }
    return () => {
      active = false;
    };
  }, [brands]);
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
    setOrigin("");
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
            brandId((current) => current || (p.items[0]?.brand_id ?? ""));
          }
        })
        .catch((e) => warn(e.message));
    return () => {
      live = false;
    };
  }, [actor, epoch]);
  useEffect(() => {
    let live = true;
    if (bid && actor)
      call<Page<Store>>("stores?brand_id=" + encodeURIComponent(bid))
        .then((p) => {
          if (live) {
            setStores(p.items);
            storeId((current) => current || (p.items[0]?.store_id ?? ""));
          }
        })
        .catch((e) => warn(e.message));
    return () => {
      live = false;
    };
  }, [bid, actor, epoch]);
  const query = new URLSearchParams({
    brand_id: bid,
    store_id: sid,
    all_stores: "true",
  });
  const scope = query.toString();
  if (start) query.set("start", start);
  if (end) query.set("end", end);
  if (origin) query.set("sample", String(origin === "sample"));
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
                if (e.target.value === bid) return;
                reset();
                setStores([]);
                storeId("");
                brandId(e.target.value);
              }}
            >
              {brands.map((b) => (
                <option key={b.brand_id} value={b.brand_id}>
                  {b.brand_name}
                  {categories[b.brand_id] && " - " + categories[b.brand_id]}
                </option>
              ))}
            </select>
          </div>
          <div className="line">
            <small className="line">
              <span className="avatar" aria-hidden="true">
                {actor.actor[0].toUpperCase()}
              </span>
              {actor.actor}
            </small>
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
                To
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
                    <option key={v} value={v}>
                      {languageName(v)}
                    </option>
                  ))}
                </select>
              </label>
              <OriginFilter
                value={origin}
                change={(value) => {
                  pick("");
                  setHistoric(undefined);
                  setOrigin(value);
                }}
              />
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
                    {attr ? "Attribute" : "Overall"} sentiment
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
                  setOrigin("");
                }}
              >
                Clear filters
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
                    <p dir="auto" lang={x.language}>
                      {x.review_text}
                    </p>
                    <small className="line">
                      <Rating value={x.star_rating} /> ·{" "}
                      {reviewDate(x.review_date ?? x.processed_at)} ·{" "}
                      {x.attributes.length}{" "}
                      {x.attributes.length === 1 ? "attribute" : "attributes"} ·{" "}
                      {languageName(x.language)}
                    </small>
                    <div className="row review-meta">
                      <small className="review-ref line">
                        ID {x.review_id}{" "}
                        {x.provenance.origin === "Synthetic" && (
                          <span className="sample-label">Sample</span>
                        )}
                      </small>
                      <Tag sign={x.overall_sentiment} />
                    </div>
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
                  {actor.roles.includes("editor") &&
                    (active.overall_confidence == null ||
                      active.attributes.some(
                        (item) => item.sentiment_confidence == null,
                      )) && (
                      <button
                        disabled={busy}
                        onClick={() => {
                          if (
                            !window.confirm(
                              "Run a new AI analysis for " +
                                active.review_id +
                                " to request missing confidence scores? This sends masked review text and business context to the AI provider and uses live quota. Only continue with synthetic data.",
                            )
                          )
                            return;
                          run(async () => {
                            await call(
                              "analyses/" +
                                encodeURIComponent(active.analysis_id) +
                                "/rescore",
                              {},
                            );
                            setHistoric(undefined);
                            refresh();
                            setView("Exports");
                          });
                        }}
                      >
                        Request missing scores
                      </button>
                    )}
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
              admin={actor.roles.includes("admin")}
              key={scope + store.config_version + brand.config_version}
              store={store}
              brand={brand}
              refresh={refresh}
            />
          )}
          {view === "Exports" &&
            (jobs.length ? (
              <History
                key={scope}
                brandId={bid}
                jobs={jobs}
                reviews={reviews}
                run={run}
                refresh={refresh}
                view={(id) =>
                  run(async () => {
                    const a = await call<Analysis>("analyses/" + id);
                    clear();
                    setOrigin("");
                    setStart("");
                    setEnd("");
                    setLanguage("");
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
                  store={
                    mode === "Revise review"
                      ? (stores.find(
                          (s) => s.store_id === revisionTarget?.store_id,
                        ) ?? store)
                      : store
                  }
                  mode={mode}
                  run={run}
                  original={
                    mode === "Revise review" ? revisionTarget : undefined
                  }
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
