import { useState } from "react";
import { Download, UploadCloud } from "lucide-react";
import {
  call,
  business,
  type Brand,
  type Store,
  type Job,
  type Preview,
  type Analysis,
} from "./api";

type Run = (fn: () => Promise<void>) => void;
export function History({
  jobs,
  run,
  refresh,
  view,
}: {
  jobs: Job[];
  run: Run;
  refresh: () => void;
  view: (id: string) => void;
}) {
  const [selection, setSelection] = useState<string[]>([]);
  async function download() {
    const blob = await call<Blob>("exports", { job_ids: selection });
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = "ReviewLens-Sandbox.xlsx";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 5000);
  }
  return (
    <>
      <div className="row panel">
        <span>
          Choose completed jobs in workbook order. Each review ID must be
          unique.
        </span>
        <button disabled={!selection.length} onClick={() => run(download)}>
          <Download size={16} />
          Export selected ({selection.length})
        </button>
      </div>
      {jobs.map((j) => (
        <section className="panel" key={j.job_id}>
          <div className="row">
            <label className="line">
              <input
                type="checkbox"
                disabled={
                  !j.counts.succeeded ||
                  !["succeeded", "partial"].includes(j.status)
                }
                checked={selection.includes(j.job_id)}
                onChange={(e) =>
                  setSelection(
                    e.target.checked
                      ? [...selection, j.job_id]
                      : selection.filter((id) => id !== j.job_id),
                  )
                }
              />
              <b>
                {j.rows.length === 1
                  ? (j.rows[0].review_id ?? "Invalid review")
                  : "Workbook"}
              </b>{" "}
              · {new Date(j.created).toLocaleString()}
            </label>
            <strong>{j.status}</strong>
          </div>
          <p>
            {j.counts.succeeded} of {j.counts.total} complete ·{" "}
            {j.counts.failed} failed
          </p>
          <div className="line">
            {j.counts.succeeded > 0 &&
              ["succeeded", "partial"].includes(j.status) && (
                <a className="button" href={"/v1/exports/" + j.job_id}>
                  <Download size={16} />
                  Download Excel
                </a>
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
          <details open={j.status !== "succeeded"}>
            <summary>Row outcomes · {j.trace_id}</summary>
            {j.rows.map((x) => (
              <div className="row" key={x.row}>
                <span>
                  Row {x.row} · {x.review_id} · {x.status} {x.error?.message}{" "}
                  {x.next_attempt &&
                    " · Next attempt " +
                      (x.attempt + 1) +
                      "/3 at " +
                      new Date(x.next_attempt).toLocaleTimeString()}
                </span>
                {x.result_id && (
                  <button onClick={() => view(x.result_id!)}>Evidence</button>
                )}
              </div>
            ))}
          </details>
        </section>
      ))}
    </>
  );
}
export function Editor({
  store,
  brand,
  run,
  refresh,
}: {
  store: Store;
  brand: Brand;
  run: Run;
  refresh: () => void;
}) {
  return (
    <>
      <section className="panel">
        <h2>
          {store.business_category} · {store.attributes.length} attributes
        </h2>
        <small>
          Taxonomy {store.taxonomy_version} ·{" "}
          {brand.supported_languages.join(", ")}
        </small>
        {store.attributes.map((n) => (
          <div key={n.id} className="node">
            <b>
              {n.parent_id && n.parent_id + " / "}
              {n.label}
            </b>
            <p>{n.definition}</p>
            <small>
              {n.id} · {n.category} {n.aliases.join(", ")}
            </small>
          </div>
        ))}
      </section>
      <form
        className="panel"
        onSubmit={(e) => {
          e.preventDefault();
          const f = new FormData(e.currentTarget);
          const label = String(f.get("name")).trim();
          const id = label.toLowerCase().replace(/\s+/g, "_");
          run(async () => {
            await call(
              "brands/" + brand.brand_id,
              {
                brand_name: brand.brand_name,
                config_version: String(Number(brand.config_version) + 1),
                supported_languages: brand.supported_languages,
                attributes: [
                  ...brand.attributes,
                  {
                    id,
                    label,
                    definition: f.get("definition"),
                    category: store.business_category,
                    parent_id: f.get("parent") || null,
                    aliases: String(f.get("aliases"))
                      .split(",")
                      .map((v) => v.trim())
                      .filter(Boolean),
                  },
                ],
              },
              "PUT",
              brand.config_version,
            );
            refresh();
          });
        }}
      >
        <h2>Add brand attribute</h2>
        <p>Applies to all {brand.brand_name} stores on future analyses.</p>
        <label>
          Name
          <input name="name" required />
        </label>
        <label>
          Definition
          <textarea name="definition" required />
        </label>
        <label>
          Parent
          <select name="parent">
            <option value="">Top level</option>
            {store.attributes.map((n) => (
              <option key={n.id} value={n.id}>
                {n.label}
              </option>
            ))}
          </select>
        </label>
        <label>
          Aliases, comma separated
          <input name="aliases" />
        </label>
        <button className="primary">Save attribute</button>
      </form>
      <form
        className="panel"
        onSubmit={(e) => {
          e.preventDefault();
          const f = new FormData(e.currentTarget);
          run(async () => {
            await call(
              "brands/" + store.brand_id + "/stores/" + store.store_id,
              {
                ...business(store),
                services: String(f.get("services"))
                  .split(",")
                  .map((v) => v.trim())
                  .filter(Boolean),
                business_description: f.get("description") || null,
                config_version: String(+store.config_version + 1),
              },
              "PUT",
              store.config_version,
            );
            refresh();
          });
        }}
      >
        <h2>Store context</h2>
        <label>
          Services, comma separated
          <input name="services" defaultValue={store.services.join(", ")} />
        </label>
        <label>
          Description
          <textarea
            name="description"
            defaultValue={store.business_description ?? ""}
          />
        </label>
        <button>Update store</button>
      </form>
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
        {store.brand_name} / {store.business_name} · {store.business_category}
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
