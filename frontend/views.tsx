import { Modal } from "./components/ui/dialog";
import { localDay, timestamp } from "./dates";
import { Fragment, useState, useEffect, useRef } from "react";
import { AttributeGroups } from "./attributes";
import { FileSpreadsheet, Download, UploadCloud } from "lucide-react";
import {
  call,
  business,
  type Node,
  type Brand,
  type Store,
  type Job,
  type Preview,
  type Analysis,
} from "./api";

type Run = (fn: () => Promise<void>) => void;
const labels: Record<string, string> = {
  succeeded: "Completed",
  failed: "Failed",
  partial: "Partially completed",
  retry_wait: "Waiting to retry",
  running: "In progress",
  queued: "Queued",
};
function Status({ status }: { status: string }) {
  const tone =
    status === "succeeded"
      ? "Positive"
      : status === "failed"
        ? "Negative"
        : status === "partial"
          ? "Mixed"
          : "Neutral";
  return (
    <span className={"tag " + tone}>
      {labels[status] ?? status.replaceAll("_", " ")}
    </span>
  );
}
// Older revisions and reviews outside the current review filters are not in the list.
function ReviewPreview({ id, text }: { id: string; text?: string }) {
  const ref = useRef<HTMLElement>(null);
  const [loaded, setLoaded] = useState("");
  useEffect(() => {
    if (text || !ref.current) return;
    let active = true;
    const observer = new IntersectionObserver((entries) => {
      if (!entries.some((entry) => entry.isIntersecting)) return;
      observer.disconnect();
      call<Analysis>("analyses/" + encodeURIComponent(id))
        .then((result) => {
          if (active) setLoaded(result.review_text);
        })
        .catch(() => {
          if (active) setLoaded("Preview unavailable");
        });
    });
    observer.observe(ref.current);
    return () => {
      active = false;
      observer.disconnect();
    };
  }, [id, text]);
  return (
    <small ref={ref} dir="auto" className="preview" title={text || loaded}>
      {text || loaded || "Loading preview..."}
    </small>
  );
}
export function OriginFilter({
  value,
  change,
}: {
  value: string;
  change: (origin: string) => void;
}) {
  return (
    <label>
      Review type
      <select value={value} onChange={(e) => change(e.target.value)}>
        <option value="">All reviews</option>
        <option value="sample">Sample reviews</option>
        <option value="submitted">User-submitted reviews</option>
      </select>
    </label>
  );
}
export function History({
  brandId,
  jobs,
  reviews,
  run,
  refresh,
  view,
}: {
  brandId: string;
  jobs: Job[];
  reviews: Analysis[];
  run: Run;
  refresh: () => void;
  view: (id: string) => void;
}) {
  const [selection, setSelection] = useState<string[]>([]);
  const [search, setSearch] = useState(""),
    [origin, setOrigin] = useState(""),
    [status, setStatus] = useState(""),
    [from, setFrom] = useState(""),
    [to, setTo] = useState("");
  const previews = new Map(reviews.map((x) => [x.analysis_id, x.review_text]));
  const visible = jobs.filter(
    (j) =>
      (!search ||
        j.rows.some((row) =>
          row.review_id?.toLowerCase().includes(search.toLowerCase()),
        )) &&
      (!origin || j.sample === (origin === "sample")) &&
      (!status || status === j.status) &&
      (!from || localDay(j.created) >= from) &&
      (!to || localDay(j.created) <= to),
  );
  const eligible = visible.filter(
    (j) => j.counts.succeeded && ["succeeded", "partial"].includes(j.status),
  );
  const selected = selection.filter((id) =>
    eligible.some((j) => j.job_id === id),
  );
  const all = eligible.length > 0 && selected.length === eligible.length;
  const ids = eligible
    .filter((j) => selected.includes(j.job_id))
    .flatMap((j) => j.rows.filter((r) => r.result_id).map((r) => r.review_id));
  const problem =
    selected.length > 100
      ? "Select up to 100 analyses."
      : new Set(ids).size !== ids.length
        ? "Choose only one version of each review ID."
        : "";
  async function download() {
    const blob = await call<Blob>(
      "exports?brand_id=" + encodeURIComponent(brandId),
      { job_ids: selected },
    );
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = "ReviewLens.xlsx";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 5000);
  }
  return (
    <>
      <div className="filters panel">
        <label>
          Review ID
          <input
            type="search"
            placeholder="Search by ID"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </label>
        <OriginFilter value={origin} change={setOrigin} />
        <label>
          Status
          <select value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">All statuses</option>
            {Object.entries(labels).map(([key, label]) => (
              <option key={key} value={key}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label>
          From
          <input
            type="date"
            value={from}
            max={to}
            onChange={(e) => setFrom(e.target.value)}
          />
        </label>
        <label>
          To
          <input
            type="date"
            value={to}
            min={from}
            onChange={(e) => setTo(e.target.value)}
          />
        </label>
        <button
          onClick={() => {
            setSearch("");
            setStatus("");
            setOrigin("");
            setFrom("");
            setTo("");
          }}
        >
          Clear filters
        </button>
      </div>
      <section className="panel">
        <div className="row">
          <small>
            Select reviews to export them to Excel. Only visible selections are
            included.
          </small>
          <button
            className="primary"
            disabled={!selected.length || !!problem}
            onClick={() => run(download)}
          >
            <Download size={16} />
            Export to Excel ({selected.length})
          </button>
        </div>
        {problem && <p role="alert">{problem}</p>}
        <div className="scroll">
          <table className="exports">
            <thead>
              <tr>
                <th>
                  <label className="line">
                    <input
                      type="checkbox"
                      checked={all}
                      disabled={!eligible.length}
                      onChange={() =>
                        setSelection(
                          all
                            ? selection.filter((id) => !selected.includes(id))
                            : [
                                ...new Set([
                                  ...selection,
                                  ...eligible.map((j) => j.job_id),
                                ]),
                              ],
                        )
                      }
                    />
                    Select all
                  </label>
                </th>
                <th>Review</th>
                <th>Submitted</th>
                <th>Status</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {visible.map((j) => {
                const single = j.rows.length === 1 ? j.rows[0] : null;
                const name = single
                  ? single.review_id || "Missing ID"
                  : "Workbook (" + j.rows.length + " reviews)";
                const preview =
                  single?.result_id && previews.get(single.result_id);
                return (
                  <Fragment key={j.job_id}>
                    <tr>
                      <td>
                        <input
                          type="checkbox"
                          aria-label={"Select " + name}
                          checked={selected.includes(j.job_id)}
                          disabled={!eligible.includes(j)}
                          onChange={(e) =>
                            setSelection(
                              e.target.checked
                                ? [...selected, j.job_id]
                                : selected.filter((id) => id !== j.job_id),
                            )
                          }
                        />
                      </td>
                      <td>
                        <b>{name}</b>{" "}
                        {j.sample && (
                          <span className="sample-label">Sample</span>
                        )}
                        {single?.result_id && (
                          <ReviewPreview
                            key={single.result_id}
                            id={single.result_id}
                            text={preview || undefined}
                          />
                        )}
                        {!single && (
                          <small className="block">
                            {j.counts.succeeded} completed · {j.counts.failed}{" "}
                            failed
                          </small>
                        )}
                      </td>
                      <td>{timestamp(j.created)}</td>
                      <td>
                        <Status status={j.status} />
                      </td>
                      <td>
                        <div className="line controls">
                          {eligible.includes(j) && (
                            <a
                              className="button"
                              href={"/v1/exports/" + j.job_id}
                            >
                              <FileSpreadsheet size={16} />
                              Download
                            </a>
                          )}
                          {single?.result_id && (
                            <button onClick={() => view(single.result_id!)}>
                              View analysis
                            </button>
                          )}
                          {j.rows.some(
                            (x) => x.status === "failed" && x.error?.retryable,
                          ) && (
                            <button
                              onClick={() =>
                                run(async () => {
                                  await call("jobs/" + j.job_id + "/retry", {});
                                  refresh();
                                })
                              }
                            >
                              Retry failed rows
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                    {(j.rows.length !== 1 || j.status !== "succeeded") && (
                      <tr>
                        <td colSpan={5}>
                          <details open={j.status !== "succeeded"}>
                            <summary>Processing details</summary>
                            <div className="processing">
                              <table aria-label="Processing details">
                                <thead>
                                  <tr>
                                    <th>Row</th>
                                    <th>Review ID</th>
                                    <th>Status</th>
                                    <th>Details</th>
                                  </tr>
                                </thead>
                                <tbody>
                                  {j.rows.map((x) => (
                                    <tr key={x.row}>
                                      <td>{x.row}</td>
                                      <td>{x.review_id || "Missing ID"}</td>
                                      <td>
                                        <Status status={x.status} />
                                      </td>
                                      <td>
                                        {x.error?.message && (
                                          <div>{x.error.message}</div>
                                        )}
                                        {x.next_attempt && (
                                          <small>
                                            Retry {x.attempt + 1} of 3 scheduled
                                            for {timestamp(x.next_attempt)}
                                          </small>
                                        )}
                                        {x.result_id && (
                                          <button
                                            onClick={() => view(x.result_id!)}
                                          >
                                            View analysis
                                          </button>
                                        )}
                                      </td>
                                    </tr>
                                  ))}
                                </tbody>
                              </table>
                            </div>
                          </details>
                        </td>
                      </tr>
                    )}
                  </Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
        {!visible.length && (
          <p>No matching analyses. Try clearing the filters.</p>
        )}
      </section>
    </>
  );
}
export function Editor({
  admin,
  store,
  brand,
  refresh,
}: {
  store: Store;
  brand: Brand;
  admin: boolean;
  refresh: () => void;
}) {
  const [dialog, setDialog] = useState<{
    item: Node | null;
    remove: boolean;
  }>();
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const item = dialog?.item;
  const children = store.attributes.filter(
    (n) => item && n.parent_id === item.id,
  );
  function manage(item: Node | null, remove = false) {
    setError("");
    setDialog({ item, remove });
  }
  async function submit(data: FormData) {
    const label = String(data.get("name") ?? "").trim();
    const id = item?.id ?? label.toLowerCase().replace(/\s+/g, "_");
    const attributes = brand.attributes.filter((n) => n.id !== id);
    if (!dialog?.remove) {
      const definition = String(data.get("definition")).trim();
      if (!label || !definition)
        return setError("Enter a name and definition.");
      if (
        store.attributes.some(
          (n) =>
            n.id !== item?.id &&
            (n.id === id || n.label.toLowerCase() === label.toLowerCase()),
        )
      )
        return setError("That attribute already exists.");
      attributes.push({
        id,
        label,
        definition,
        category: item?.category ?? store.business_category,
        parent_id: String(data.get("parent") || "") || null,
        aliases: String(data.get("aliases"))
          .split(",")
          .map((v) => v.trim())
          .filter(Boolean),
      });
    }
    setSaving(true);
    try {
      await call(
        "brands/" + brand.brand_id,
        {
          brand_name: brand.brand_name,
          config_version: String(Number(brand.config_version) + 1),
          supported_languages: brand.supported_languages,
          attributes,
        },
        "PUT",
        brand.config_version,
      );
      setDialog(undefined);
      refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Unable to save changes.");
    } finally {
      setSaving(false);
    }
  }
  const descendants = new Set(item ? [item.id] : []);
  for (const node of store.attributes) {
    let parent = node.parent_id;
    while (parent) {
      if (parent === item?.id) {
        descendants.add(node.id);
        break;
      }
      parent = store.attributes.find((n) => n.id === parent)?.parent_id ?? null;
    }
  }
  return (
    <>
      <AttributeGroups
        store={store}
        brand={brand}
        manage={admin ? manage : undefined}
      />
      {dialog && (
        <Modal
          title={
            dialog.remove
              ? "Delete attribute"
              : item
                ? "Edit attribute"
                : "Add attribute"
          }
          close={() => {
            if (!saving) setDialog(undefined);
          }}
        >
          <p>
            Changes apply to future analyses at all {brand.brand_name} stores.
          </p>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void submit(new FormData(e.currentTarget));
            }}
          >
            {dialog.remove ? (
              <p>
                {children.length
                  ? "Move or remove its sub-attributes first."
                  : "Delete " + item?.label + "?"}
              </p>
            ) : (
              <>
                <label>
                  Name
                  <input
                    name="name"
                    placeholder="e.g. Packaging"
                    defaultValue={item?.label}
                    required
                  />
                </label>
                <label>
                  Definition
                  <textarea
                    name="definition"
                    placeholder="How well packaging protects an order during delivery."
                    defaultValue={item?.definition}
                    required
                  />
                </label>
                <label>
                  Group under
                  <select name="parent" defaultValue={item?.parent_id ?? ""}>
                    <option value="">Top level</option>
                    {store.attributes
                      .filter((n) => !descendants.has(n.id))
                      .map((n) => (
                        <option value={n.id} key={n.id}>
                          {n.label}
                        </option>
                      ))}
                  </select>
                </label>
                <label>
                  Other names, separated by commas
                  <input
                    name="aliases"
                    placeholder="Wrapping, containers"
                    defaultValue={item?.aliases.join(", ")}
                  />
                </label>
              </>
            )}
            {error && <p role="alert">{error}</p>}
            <div className="line">
              <button
                type="button"
                disabled={saving}
                onClick={() => setDialog(undefined)}
              >
                Cancel
              </button>
              <button
                className={dialog.remove ? "Negative" : "primary"}
                disabled={saving || (dialog.remove && children.length > 0)}
              >
                {dialog.remove ? "Delete attribute" : "Save attribute"}
              </button>
            </div>
          </form>
        </Modal>
      )}
    </>
  );
}
export function Intake({
  store,
  mode,
  run,
  done,
  original,
}: {
  store: Store;
  mode: string;
  run: Run;
  done: () => void;
  original?: Analysis;
}) {
  const [preview, set] = useState<Preview>();
  const bulk = mode === "Import Excel";
  const masked = original?.review_text.includes("█");
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        const f = new FormData(e.currentTarget);
        run(async () => {
          if (bulk) {
            f.set("brand_id", store.brand_id);
            f.set("store_id", store.store_id);
            f.set("operation", "analyse");
            f.set("schema_version", "1.0");
            if (!preview) {
              set(await call<Preview>("preview", f));
              return;
            }
            await call("imports", f);
          } else
            await call(
              original
                ? "reviews/" + original.review_ref + "/revisions"
                : "analyses",
              {
                expected_revision: original?.revision,
                review: {
                  business: business(store),
                  review_id: f.get("id"),
                  review_text: f.get("review"),
                  star_rating: Number(f.get("stars")) || null,
                  review_date:
                    f.get("date") === original?.review_date?.slice(0, 10)
                      ? original.review_date
                      : f.get("date") || null,
                  source: original?.source ?? "manual",
                },
              },
            );
          done();
        });
      }}
    >
      <p>
        {store.brand_name} · {store.business_category}
      </p>
      {bulk ? (
        <>
          <label>
            <UploadCloud />
            Excel workbook (.xlsx)
            <input
              required
              name="file"
              type="file"
              accept=".xlsx"
              onChange={() => set(undefined)}
            />
          </label>
          <small>
            Review ID and Review Text required. Up to 100 rows, 2 MB.
          </small>
          {preview && (
            <section className="info">
              <p>{preview.headers.join(" · ")}</p>
              <b>
                {preview.valid} valid · {preview.invalid} invalid ·{" "}
                {preview.duplicates} duplicates
              </b>
              {preview.rows.map((x) => (
                <p key={x.row}>
                  Row {x.row} · {x.error}
                </p>
              ))}
            </section>
          )}
        </>
      ) : (
        <>
          <label>
            Review ID
            <input
              name="id"
              required
              readOnly={!!original}
              defaultValue={original?.review_id}
            />
          </label>
          <label>
            Review text
            <textarea
              name="review"
              maxLength={1500}
              rows={5}
              required
              aria-describedby={masked ? "masked-review" : undefined}
              defaultValue={masked ? "" : original?.review_text}
            />
          </label>
          {masked && (
            <small id="masked-review">
              Private text was masked. Enter the complete revised review.
            </small>
          )}
          <div className="line">
            <label>
              Star rating
              <select name="stars" defaultValue={original?.star_rating ?? ""}>
                <option value="">Unrated</option>
                {[1, 2, 3, 4, 5].map((v) => (
                  <option key={v}>{v}</option>
                ))}
              </select>
            </label>
            <label>
              Review date
              <input
                type="date"
                name="date"
                defaultValue={original?.review_date?.slice(0, 10)}
              />
            </label>
          </div>
        </>
      )}
      <small>
        Synthetic inputs only. Analysis sends masked text and business context
        to Groq.
      </small>
      <button className="primary" disabled={preview?.valid === 0}>
        {bulk && !preview ? "Preview workbook" : "Start analysis"}
      </button>
    </form>
  );
}
