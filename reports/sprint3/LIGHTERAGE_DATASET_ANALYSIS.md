# Lighterage reference and missing inputs

**PARTIAL:** four published components were located. No approved all-in transfer service rate was found for the S1 cargo and date.

- [SMP Kolkata indexed scale, effective 1 May 2025, §22.3](https://smportkolkata.shipping.gov.in/smpk/wp-content/uploads/2025/05/SOR-w.e.f.-01.05.2025-Indexed-KDSHDC_160525-1.pdf#page=58): Sandheads marine charge of 7.473 cents/GRT for foreign-going vessels or INR 3.67/GRT for coastal vessels. Includes anchorage, excludes port dues. Certain daughter vessels also qualify under the section. This is **not** priced per tonne transferred and does not buy a barge, crane, stevedore, or onward delivery. No current applicability is asserted.
- [Visakhapatnam 2023 gazetted schedule §3.3](https://vpt.shipping.gov.in/admin_assets/uploads/1684308729_SoR-2023%20Gazette%20Notified.pdf#page=15): INR 3.81/t lighterage/uptopping at eligible non-BOT berths, in addition to applicable INR 7.64/t wharfage for eligible other-port cargo. They are different charges. Published tonne basis is not mapped to WMT or DMT; any superseding rate and applicability remain unconfirmed.
- [Paradip official tariff catalogue](https://paradipport.gov.in/port-charges/) has a dated tariff and distinct stevedoring/handling schedules. No applicable Sandheads/Dhamra-equivalent service quote was established. Dhamra's berth capabilities likewise do not price an offshore dry-bulk operation.

[Reference rows](../../Data%20Collection/03_Processed_Data/Sprint3/lighterage_costs_reference.csv) preserve original units and blank unknown fields. No currency conversion, assumed tax, cargo-tonnage calculation using GRT, or substitution into operational configuration was made. The explicit development reference loader refuses operational access; prices are not converted into solver tariffs.

| Missing input | Owner | Needed evidence |
|---|---|---|
| Service, dates, cargo and location | Chartering / port agent | Written Sandheads/Sagour availability and coking-coal service scope |
| Variable, fixed, minimum, tax and extras | Procurement | Binding quote with effective/expiry dates, tonne basis, and clear crane, stevedoring, wharfage and dues inclusion |
| Transfer limit and throughput | Marine operations | Vessel/barge limits, fleet availability, tides, weather restrictions, daily throughput and safe transfer window |
| Onward cost, time and delivery | Coastal carrier | Route, schedule, tariff, berth permissions, cargo handling and receipt obligations |

The isolated synthetic fixture uses an explicitly assumed USD/WMT tariff; variable plus fixed charges are tested and based on transferred tonnes. Unknown currency/units or unavailable/expired/unverified tariffs are not accepted as complete costs.
