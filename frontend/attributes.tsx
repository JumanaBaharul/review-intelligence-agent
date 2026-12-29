import { Lamp, Scale, HandHeart } from "lucide-react";
import {
  Layers,
  Plus,
  Utensils,
  Users,
  Clock,
  Sparkles,
  Wallet,
  Package,
  HeartPulse,
  Car,
  Headphones,
} from "lucide-react";
import type { Store, Brand, Node } from "./api";
import { languageName } from "./detail";

const descriptions: Record<string, string> = {
  food_quality: "Freshness, preparation and consistency of the food served.",
  taste: "Flavour, seasoning and balance in each dish.",
  staff_behaviour: "How politely and attentively staff treat customers.",
  ambience: "Comfort, lighting, music and noise levels.",
  cleanliness: "Hygiene of shared spaces, surfaces and facilities.",
  pricing: "Affordability and value for money.",
  delivery: "Delivery speed, accuracy and condition on arrival.",
  waiting_time: "How long customers wait before receiving service.",
  hospitality: "How welcome and cared for guests feel.",
  portion_size: "Whether the amount served meets expectations.",
  service_quality: "Speed, accuracy and consistency of service.",
  doctor_expertise: "How well doctors explain diagnoses and treatment options.",
  treatment_quality: "Patient feedback on treatment and recovery.",
  facilities: "Availability, comfort and condition of amenities.",
  billing: "Accuracy and clarity of invoices and payments.",
  appointment_management: "Ease of booking, rescheduling and checking in.",
  patient_care: "Attention to patient comfort, concerns and follow-up.",
  product_quality: "Durability, condition and performance of purchases.",
  product_availability: "Whether shoppers can find the items they need.",
  staff_assistance: "Help finding products and comparing options.",
  billing_speed: "Time spent checking out and paying.",
  store_cleanliness: "Tidiness of aisles, shelves and checkout areas.",
  offers: "Availability and clarity of discounts and promotions.",
  customer_service: "Help with purchases, questions and returns.",
  return_policy: "Ease of returning purchases or getting a refund.",
  transaction_speed: "Time taken to complete transfers and payments.",
  loan_processing: "Clarity and speed of applications and approvals.",
  customer_support: "How easy it is to get helpful answers.",
  transparency: "How clearly terms, fees and conditions are explained.",
  charges: "Fairness and accuracy of fees.",
  digital_banking: "Ease and reliability of online and mobile banking.",
  issue_resolution: "How quickly and effectively problems are resolved.",
  technician_expertise: "Skill in identifying and fixing vehicle problems.",
  delivery_punctuality: "Whether the vehicle is ready at the promised time.",
  repair_cost: "Fairness of repair prices compared with the estimate.",
  spare_parts_availability: "Whether required parts are available when needed.",
  vehicle_condition: "Condition of the vehicle at handover.",
};
function iconFor(id: string) {
  if (id === "ambience") return Lamp;
  if (id === "portion_size") return Scale;
  if (id === "hospitality") return HandHeart;
  if (/food|portion|taste/.test(id)) return Utensils;
  if (/staff|hospitality/.test(id)) return Users;
  if (/waiting|speed|punctuality/.test(id)) return Clock;
  if (/clean|ambience/.test(id)) return Sparkles;
  if (/pricing|billing|charges|cost/.test(id)) return Wallet;
  if (/product|delivery/.test(id)) return Package;
  if (/patient|doctor|treatment/.test(id)) return HeartPulse;
  if (/vehicle|technician/.test(id)) return Car;
  if (/service|support/.test(id)) return Headphones;
  return Layers;
}

export function AttributeGroups({
  store,
  brand,
  manage,
}: {
  store: Store;
  brand: Brand;
  manage?: (item: Node | null, remove?: boolean) => void;
}) {
  const roots = store.attributes.filter((n) => !n.parent_id);
  const nested = store.attributes.length - roots.length;
  function card(n: Node) {
    const children = store.attributes.filter(
      (child) => child.parent_id === n.id,
    );
    const custom = brand.attributes.some((item) => item.id === n.id);
    const Icon = iconFor(n.id);
    return (
      <div className="attribute-card" key={n.id}>
        <h3>
          <Icon size={18} aria-hidden="true" />
          {n.label}
        </h3>
        <p>{custom ? n.definition : (descriptions[n.id] ?? n.definition)}</p>
        {n.aliases.length > 0 && (
          <small>Also known as {n.aliases.join(", ")}</small>
        )}
        {custom && manage && (
          <div className="line controls">
            <button onClick={() => manage(n)}>Edit</button>
            <button onClick={() => manage(n, true)}>Delete</button>
          </div>
        )}
        {children.length > 0 && (
          <details>
            <summary>Sub-attributes ({children.length})</summary>
            {children.map(card)}
          </details>
        )}
      </div>
    );
  }
  return (
    <section className="panel">
      <div className="row">
        <div>
          <h2>
            {roots.length} {roots.length === 1 ? "attribute" : "attributes"}
            {nested > 0 &&
              " · " +
                nested +
                (nested === 1 ? " sub-attribute" : " sub-attributes")}
          </h2>
          <small>
            Supported languages ·{" "}
            {brand.supported_languages.map(languageName).join(", ")}
          </small>
        </div>
        {manage && (
          <button className="primary" onClick={() => manage(null)}>
            <Plus size={16} />
            Add attribute
          </button>
        )}
      </div>
      <div className="attribute-grid">{roots.map(card)}</div>
    </section>
  );
}
