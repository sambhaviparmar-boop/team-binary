# Project Review & Technical Guidance: FreightIQ
**Team:** Team Binary (LNCT Binary)  
**Domain:** Maritime Logistics & Bulk Commodity Supply Chain  
**Project Title:** FreightIQ — Intelligent Freight Forecasting & Vessel Optimization  
**Target Stakeholders:** Ministry of Steel, PSU Chartering Desks (SAIL, RINL, NTPC, Coal India), Indian Ports Association  

---

## 1. Executive Summary & Valuation
Team Binary tackles a high-impact, multi-million-dollar industrial logistics challenge: volatile dry-bulk ocean freight pricing and port-vessel mismatch for commodities (coking coal, iron ore) imported to India's East Coast (Paradip, Haldia, Visakhapatnam, Dhamra). 

**Core Value Proposition:** Combining predictive time-series forecasting of freight rate windows with physical constraint-based vessel matching and port demurrage early warning.

**Key Strengths of Submission:**
- Direct alignment with national priorities (Smart India Hackathon SIH 2026, Ministry of Steel).
- Clear identification of major cost drivers: volatile spot fixtures vs contract-of-affreightment (COA), vessel deadheading, and catastrophic port demurrage fees ($20k–$40k/day).
- Sound initial choice of technologies: OR-Tools for constraint satisfaction, LightGBM/Prophet for time series, TimescaleDB/PostGIS for maritime tracking.

---

## 2. Technical Feasibility & Critical Blind Spots

1. **Uncertainty & The Fallacy of 90-Day Point Forecasts:**
   - Dry bulk freight rates (Baltic Dry Index - BDI, Baltic Capesize Index - BCI) are notoriously non-stationary and driven by external macro shocks (geopolitical crises, Red Sea diversions, Panama Canal droughts, Chinese steel production quotas).
   - *Risk:* Using Prophet or LightGBM to generate single-line 90-day spot price forecasts will fail in real operations. The prediction intervals will be so wide that a single point estimate will mislead chartering officers.

2. **Proprietary Data Paywalls vs Public Proxies:**
   - Official Baltic Exchange fixture data and real-time satellite AIS vessel position streams (e.g. Lloyd's List, MarineTraffic API) cost tens of thousands of dollars annually.
   - *Risk:* The team correctly identifies using lagged public reports (Hellenic Shipping News, Platts summaries) and open AIS. However, the prototype risks stalling if the data pipeline architecture is not formalized immediately.

3. **Decoupled Forecasting and Optimization:**
   - The proposal treats "Forecasting" and "OR-Tools Matching" as two independent sequential blocks. In reality, optimization under uncertainty requires **stochastic or scenario-based optimization** (e.g. balancing the expected savings of waiting for a lower rate against the probability of congestion-induced demurrage).

---

## 3. EPAM Industry-Grade Engineering Recommendations

### A. Transition from Point Forecasts to Probabilistic Confidence Bands
- Replace simple point regression with **Quantile Regression (LightGBM with quantile loss at 10th, 50th, and 90th percentiles)** or Monte Carlo simulation.
- Provide chartering managers with a **Risk/Reward Probability Matrix**: e.g., *"There is a 72% probability that Capesize rates on the Hay Point (Australia) to Paradip lane will decrease by $1.80/tonne over the next 14 days, with a 15% risk of port congestion exceeding 5 days."*

### B. Formalize the Physical Maritime Constraint Engine (OR-Tools)
Implement exact physical port restrictions for East Coast Indian ports:
- **Haldia:** Severe draft restrictions (~7.5m - 8.5m), tidal locks, LOA constraints. Must calculate the economics of **lighterage at Sandheads** vs transshipment at Dhamra.
- **Paradip:** Mechanized coal berths vs manual berths, draft limits (~14.5m), demurrage penalty schedules.
- **Formulate as Mixed-Integer Linear Programming (MILP):**
  $$\min \quad \text{Ocean Freight Cost} + \text{Lighterage/Bunkering Cost} + \mathbb{E}[\text{Demurrage Penalty}]$$
  subject to vessel draft $\le$ port allowable draft(tide), beam $\le$ berth limits, and delivery deadline $\ge$ required laycan window.

### C. Build a Synthetic "Market Replay" Benchmark Suite
- Since live real-time feeds are restricted, construct a 5-year historical benchmark dataset (2020–2025) using historical CEA coal stocks, published DGCIS import volumes, and publicly scraped historical Baltic index trends.
- Demonstrate that if FreightIQ were used between 2022 and 2024, it would have saved $X million in demurrage and charter costs compared to naive spot booking.

---

## 4. Recommended 4-Sprint MVP Phasing Roadmap

| Sprint | Milestone / Deliverable | Acceptance Criteria |
| :--- | :--- | :--- |
| **Sprint 1: Historical Data Warehouse & Ingestion** | TimescaleDB schema storing historical freight indices, port specifications, and trade lane distances. | Clean database populated with 3+ years of weekly bulk indices and physical berth constraints for Paradip, Vizag, and Haldia. |
| **Sprint 2: Probabilistic Rate Forecasting Engine** | Quantile regression model predicting 30/60-day freight price distributions. | Backtested model achieving <8% MAPE on 30-day forecast windows with validated 80% prediction intervals. |
| **Sprint 3: OR-Tools Port & Vessel Optimization** | Mathematical optimization solver matching cargo volume to optimal vessel class and port. | Engine correctly selects Capesize vs Panamax vs lighterage for 10 challenging test scenarios; enforces draft/LOA limits. |
| **Sprint 4: Scenario "What-If" Dashboard & Savings Report** | Interactive React/Plotly cockpit for PSU procurement desks. | Users can run "What-If" simulations (e.g. cyclone delay in Bay of Bengal) and receive automated alternative routing recommendations. |

---

## 5. Socratic Defense Questions for Team Binary
1. *If a Panamax vessel arrives at Haldia Port during a neap tide and draft is restricted to 7.8 meters, how does your OR-Tools engine mathematically model the tradeoff between waiting for spring tide vs offshore lighterage at Sandheads?*
2. *How does your forecasting model detect structural market breaks (such as a sudden geopolitical rerouting around the Cape of Good Hope) that invalidate historical time-series patterns?*
3. *What specific baseline will you measure FreightIQ against to prove a 10–15% annual logistics savings?*
