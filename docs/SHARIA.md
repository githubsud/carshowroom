# SayyaraDMS — Sharia compliance (الالتزام بأحكام الشريعة الإسلامية)

**Audience:** everyone who designs, builds, reviews or sells SayyaraDMS, including AI assistants working in this repository.
**Status:** **binding** (product owner, 2026-10-03; DECISIONS D-132). This file overrides any other document, default or request that conflicts with it.

> **The rule.** SayyaraDMS does not offer, compute, record or describe anything that contradicts Islamic Sharia (أحكام الشريعة الإسلامية). A feature that would do so is not built. If a request or an existing behaviour might conflict, it is stopped, recorded below under §5 as **SHARIA REVIEW**, and only built after the product owner confirms it, ideally with a qualified scholar.
>
> **القاعدة.** البرنامج لا يقدّم ولا يحسب ولا يسجّل ولا يصف أي شيء يخالف أحكام الشريعة الإسلامية. أي خاصية تخالفها لا تُبنى، وأي طلب أو سلوك فيه شبهة يتوقف ويُسجَّل للمراجعة الشرعية قبل تنفيذه.

This file states principles and how the app applies them. It is **not a fatwa**: points marked for review should be confirmed by a qualified scholar before the first real showroom goes live.

---

## 1. Principles

| # | Principle | What it means for the app |
|---|---|---|
| S-1 | **No riba (لا ربا).** No interest on any debt, loan or late payment | No interest rate, interest income or interest expense anywhere. No charge grows with time on money owed |
| S-2 | **A deferred-price sale is a sale, not a loan (بيع التقسيط / البيع بالأجل).** Selling a car for more on installments than for cash is permitted when the price is agreed once, at the contract | The installment price is fixed when the sale is posted and **never changes**: no increase for late payment, no rescheduling for a higher price. The difference is **sale profit**, never "interest" (فائدة) |
| S-3 | **No late penalties (لا غرامات تأخير)** that become income | No late fees. (A charity-pledge penalty, if ever wanted, needs scholar review and must never be the showroom's income) |
| S-4 | **Own before you sell (لا تبع ما ليس عندك).** | A car is sold only after its purchase is recorded (business rule 5). A consigned car is sold by the showroom **as the owner's agent**, never as its own |
| S-5 | **Partnership (الشركة):** profit by the agreed ratio; **loss by each partner's share of the capital** | See §5, item R-1 |
| S-6 | **Investment in a car (المضاربة / المشاركة):** the investor shares profit by an agreed ratio and bears loss of capital as Sharia allows; **no guaranteed return and no guaranteed capital** | Car-level investors are designed under this rule (§5, R-5) |
| S-7 | **Loans are interest-free (القرض الحسن).** | Loans to or from partners carry no interest field and repay exactly what was lent |
| S-8 | **No sale of debt at a discount (بيع الدين).** | No discounting of installment receivables or post-dated cheques, and no selling them to a third party |
| S-9 | **No gharar (الغرر):** the car, the price and the payment terms are known to both parties | Every sale states the car, the full price, and how and when it is paid |
| S-10 | **Wording matters.** | Arabic and English labels, documents, reports and messages never call a sale's gain "فائدة" or "interest" |

## 2. How the app applies them today

| Area | Behaviour | Principles |
|---|---|---|
| Installment sale at a higher price | Optional per showroom (Settings → Policies → ثمن البيع بالتقسيط). The **price difference (فرق سعر التقسيط)** is set once on the sale (an amount, or a percentage of the rest that is turned into a fixed amount), recorded as **sale profit** on 4300 "أرباح البيع بالتقسيط" on the sale date (D-130). The contract and invoice show **one total price** and state that it never increases with late payment | S-1, S-2, S-9, S-10 |
| Installments | Schedules are fixed at the sale. Payments only reduce what is owed; nothing is ever added to it | S-1, S-2 |
| Late payment | No late fees (Q-23, confirmed by the pilot) | S-3 |
| Bounced cheque | Bank charges are borne by the showroom by default; recharging the customer is optional and only for the **actual** charge (P-07) | S-1, S-3 |
| Deposit (عربون) | Refunded or kept in full, as agreed (D-72; the pilot refunds) | §5, R-3 |
| Selling a car | Only after its purchase is recorded; consigned cars as the owner's agent | S-4 |
| Discount | A reduction of the price agreed at the sale (D-124) | — |
| Loss of the showroom | A period's net loss is borne by each partner's capital, never by the agreed profit percentages (D-140) | S-5 |
| Partner loans | No interest; repayment never more than owed (D-63) | S-7 |
| Partner in one car | Profit by capital share after the showroom's management share (a % of the profit, never a fixed fee); a loss by capital share only; no guaranteed return; a balance left with the showroom earns nothing. Before an installment sale the showroom buys his share of the car (D-137) | S-5, §5 R-5, R-8 |
| Receivables and cheques | Never sold or discounted | S-8 |
| Subscription billing | Manual invoices; an unpaid subscription is suspended, never charged extra (D-116) | S-1, S-3 |

## 3. Wording (Arabic)

| Use | Do not use |
|---|---|
| فرق سعر التقسيط، ثمن البيع بالتقسيط، أرباح البيع بالتقسيط | فائدة، فوائد، سعر الفائدة، تمويل بفائدة |
| الثمن ثابت ولا يزيد بالتأخير | غرامة تأخير |
| قرض حسن / سلفة | قرض بفائدة |

## 4. Process

1. Every new feature, rule or text is checked against §1 before it is built. The check is part of the definition of done (code review and the DECISIONS entry).
2. Anything uncertain is recorded in §5 as **SHARIA REVIEW** and is not built until confirmed.
3. A qualified scholar reviews this file and §5 before the first real showroom goes live (Q-43).

## 5. Open points (SHARIA REVIEW)

| # | Point | Current behaviour | Proposed handling |
|---|---|---|---|
| R-1 | **Loss sharing between partners.** In a partnership, loss must follow each partner's share of the capital; profit may follow an agreed ratio | **Fixed 2026-12-25 (D-140):** profit follows the agreed percentages; a period's net loss follows capital (3100, weighted by days). Losses distributed before that stay as posted. **Still open:** with `PER_CAR` **and** `CARRY_FORWARD` together, a car's loss is charged at the sale by the agreed percentages and is not corrected at the close, because the net loss is carried rather than split | Confirm with a scholar, including netting one car's loss against the others in the same period |
| R-2 | **Pricing the installment difference by a percentage of the rest.** | The percentage is only a calculator: the result is a fixed amount agreed at the sale | Believed acceptable because the price is fixed once; confirm with a scholar |
| R-3 | **Keeping a deposit (بيع العربون)** when the buyer withdraws | Allowed as a full forfeit (D-72) | Accepted by the Hanbali school and widely by contemporary scholars; confirm. The pilot refunds in practice |
| R-4 | **Consignment at a net price** ("sell above X, keep the rest") | Supported (net-price terms, D-91) | Discussed by the scholars; many permit it when the net is known. Confirm |
| R-5 | **Car-level investors** (a trader funds one car) | Built 2026-12-20 (D-137): profit by capital share after the showroom's management share (a % of profit only), loss by capital share only, no guaranteed return, a left balance earns nothing | Build only as mudaraba/musharaka: profit by agreed ratio, loss on capital per Sharia, no guaranteed return or capital. The pilot asked for it again on 2026-10-25; terms answered 2026-12-20 (DECISIONS D-136): one partner per car, profit by capital share after an optional management share of the profit for the showroom, loss by capital share only. Follow-ups in Q-45 |
| R-8 | **Car partner leaving before an installment sale.** The owner says the partner "takes his profit in cash and leaves" and the installment difference is the showroom's (D-136) | Not built | Allowed only if the showroom **buys the partner's share of the car** for an agreed cash price **before** the installment sale; the car is then wholly the showroom's and it sells it on installments. It must **not** be the partnership selling on installments and the showroom paying the partner cash now for his part of the debt: that is selling a debt for less (بيع الدين / riba). **Built this way (D-137): the app refuses an installment sale of a car that still has a partner.** The pilot confirms this is what they do (D-138). A partner staying in for the installments was dropped by the pilot (D-139); if it is ever asked for again: then he shares in the price difference too, takes his part only as installments are collected, and is never paid his part of the debt early at a discount. Confirm with a scholar |
| R-9 | **Financiers (الممولين)** who leave money with the showroom and share in the yearly profit (D-136, Q-35) | Not built | Only as mudaraba/musharaka: an agreed share of the **actual** profit, loss on the capital, no fixed or guaranteed return. A balance a partner just leaves after a sale is a debt the showroom owes and must earn nothing. Also confirm distributing a year's profit that includes installment differences not yet collected (recognised at the sale, D-130). **Pilot model (D-138):** of the profit the showroom first takes 50% for managing, the other 50% is split by money between the showroom and the financier (a mix of mudaraba and musharaka, accepted by many scholars when the ratios are agreed in advance and loss follows the money). **Conflict (D-139, 2026-12-25): the pilot says a loss falls on the showroom's treasury and the financier has "zero risk". A share of profit with the capital guaranteed is a loan with a return (riba), so this is BLOCKED and must not be built that way.** Acceptable: one car's loss is covered by the year's other profits, and only a **net** loss reduces each side's money; the showroom alone bears a loss caused by its own negligence or breach. For the scholar: raising the financier's part in a weak year (at most a voluntary gift after the result, never promised or expected), and paying out profit on installments not yet collected. Follow-up Q-47 |
| R-10 | **Waiving a car partner's small loss share** (D-138: "we don't charge him 5,000 or 10,000") | Not built | Permissible as a voluntary gift **after** the loss is known (تبرع). It must never be promised in advance, since a promise to cover his loss guarantees his capital. Confirm; if built, it is a separate, optional action after the sale |
| R-6 | **Bank interest received** on a showroom's bank account | No account for it | If it ever arises, record it apart (not as profit) for purification/charity; never in distributable profit. Confirm the treatment |
| R-7 | **Recharging bounced-cheque charges to the customer** | Optional, actual amount only (P-07) | Confirm that recovering the actual bank charge is acceptable |
| R-11 | **Profit share above the capital share for a partner who does not work.** Many scholars do not allow a partner who does not work in the business to take a bigger part of the profit than his part of the capital | The app accepts any agreed percentages (total 100%) and does not block it | For the scholar. If confirmed, warn or block when such a partner's percentage is above his capital share |

## 6. Related decisions

D-130 (installment price difference recognised as sale profit at the sale), D-132 (this policy), D-136 to D-139 (car partners and financiers, R-5, R-8 to R-10), D-40 and D-140 (profit and loss sharing, see R-1), D-63 (partner loans), D-72 (deposits), D-91 (consignment terms), P-07 (bank charges), Q-23 (no late fees).
