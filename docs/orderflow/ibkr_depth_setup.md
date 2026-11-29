# 📖 IBKR order book — your setup checklist (2026-11-29)

Your words, 2026-11-29: *"Let's do IBKR with API please"*. On the account: *"Not yet, I'll set it up"*.

🔴 Outside Gajjala's playbook — he reads volume bars, not the book. You chose it anyway.
DISPLAY ONLY. UNMEASURED. READ-ONLY.

You do every step below yourself. Nobody else buys anything, types a password, or logs in for you.
Nothing in this file is a password, an account number or a login — and nothing ever should be.
The build behind it: `docs/orderflow/depth_book.md`.

---

## 1. What this is, and what it is not

- A live order book (Level 2) for **at most three stocks at a time**.
- For **you alone**. Nobody else may see it: a second viewer counts as redistributing exchange data.
- It opens from the `📖 Book` button on the ⤢ chart of a 🚩 or 👀 card.
- 🔴 Outside Gajjala's playbook.
- **UNMEASURED.** No study says the book predicts price.
- **Nothing rings on it.** No alert, no gate, no push and no sort uses it.
- The panel's ⓘ fold says, word for word:
  resting orders on lit venues only — about half of US volume trades off-exchange; orders can be pulled (spoofing); UNMEASURED — no study says the book predicts price
- Until your account is live, the panel runs on a made-up feed and says **FAKE FEED** in red.

## 2. Open an IBKR Pro account

- Pick **IBKR Pro**. The API needs Pro.
- When IBKR asks about market data, declare **non-professional** status.
  Non-professional prices are the low ones. A wrong answer here raises every price.

## 3. Fund it to IBKR's minimum for live market data

IBKR has a minimum account balance before it sells live market data.
This checklist does not print a number: **check IBKR's current rule** on its own page.

https://www.interactivebrokers.com/support/faq/content/market-data-subscription-minimum-maintenance-32666443

## 4. Subscribe to the US depth package

IBKR's own FAQ names the package for US-stock Level 2:

https://www.interactivebrokers.com/support/faq/content/market-data-package-need-see-60330957

The pricing page:

https://www.interactivebrokers.com/en/pricing/market-data-pricing.php

What we read, and when. **Every price here: confirm on IBKR's page.**

| Line | Price, non-professional | Read on | Status |
|---|---|---|---|
| NASDAQ TotalView-OpenView | USD 16.50 a month | 2026-10-01, IBKR's table | confirm on IBKR's page |
| NASDAQ TotalView-OpenView **EDS** (the API add-on) | USD 1.00 a month | 2026-10-01; a search summary repeated it 2026-11-29 | confirm on IBKR's page |
| Level 1 networks A, B and C (needed first) | part of the total below | 2026-10-01 | confirm on IBKR's page |
| All in | about USD 22 a month | 2026-10-01 | confirm on IBKR's page |

- **TICK THE EDS LINE.** A summary of IBKR's page says the API gets **no NASDAQ data at all** without it.
  That summary was not read first-hand: confirm it on the page.
- On 2026-11-29 IBKR's pages refused our reader (HTTP 403). A search summary that day showed TotalView at USD 15.00,
  not 16.50. We could not check which is current: confirm on IBKR's page.
- **IBKR's page is the truth.** Read it again at the moment you subscribe.

**What this package shows.**
As far as we know, TotalView-OpenView is NASDAQ's OWN order book. The NYSE, NYSE Arca and Cboe books are separate IBKR packages and cost extra. So the panel will show one venue's resting orders, not every exchange's. The panel prints the venue codes it actually receives. Confirm on IBKR's page before you pay, and tell me if you want the other books too.

(Which packages to buy is your call, before you pay.)

## 5. Pick the start date

Per the 2026-10-01 read, a subscription started in the middle of a month is billed for the **whole month**.
So start on the 1st.

Today is 2026-11-29. Subscribing on **Tuesday 12-01** saves a month.

Confirm that billing footnote on the pricing page first.

## 6. Install IB Gateway and log in yourself

- Install **IB Gateway (stable)** on this Mac. Not TWS, not the "latest" channel.
- Log in **yourself**. The two-factor prompt comes to your phone.
- Nobody else ever holds the login. The app never stores it and never asks for it.

## 7. Gateway API settings

In IB Gateway: **Configure → Settings → API → Settings**.

| Setting | Set it to |
|---|---|
| Enable ActiveX and Socket Clients | **ON** |
| **Read-Only API** | **ON — required** |
| Socket port | **4001** |
| Allow connections from localhost only | stays **ON** |
| Trusted IPs | **127.0.0.1** only |

Why 127.0.0.1 is enough: we measured it on this Mac on 2026-11-29. The app's container reaches the Gateway as
127.0.0.1. No docker address is needed.

The app cannot see whether Read-Only API is ticked — only you can. On the live login that tick is the ONE thing that stops any program on this Mac from sending an order through the Gateway.

## 8. One login at a time

Opening TWS or the IBKR phone app with the **same username** pauses the book.
The panel then says: `IBKR paused market data — another login is using this username`.
Close the other login and the book comes back.

## 9. The Gateway's habits

As we understand IBKR's normal behaviour (to confirm in the first week):

- it restarts itself once a day;
- it asks for a fresh login about once a week.

When the panel says `not connected — IB Gateway not running`, open the Gateway and log in. The book comes back by itself.

## 10. Optional: the paper login instead

In IBKR's Account Settings you can turn on **"share real-time market data with paper account"**.
The paper login uses port **4002** instead of 4001.

- Gain: no live order is possible on the paper login at all.
- Cost: the sharing takes time to switch on, and it stops while the live login is in use elsewhere.
- Built default: the live login on 4001 with Read-Only API ON.

Which login the app uses is your call.

## 11. Tell me it is ready

Send me exactly this sentence:

**IBKR is ready**

Add which login it is: **live** (port 4001) or **paper** (port 4002).

Never send a password, a code or an account number.

## 12. What I do then

1. Switch the app's feed from the fake one to IBKR (one setting: `DEPTH_PROVIDER` from `fake` to `ibkr`).
2. Deploy the depth service only.
3. Read the app's status page for the book: connected, tasks alive, the venue list IBKR says your packages cover.
4. Open one busy NASDAQ stock **with you**. Compare five levels a side against the Gateway's own book window.
5. Check the size unit (shares or round lots).
6. Check the row-rule counters (they tell whether IBKR's row updates read the way we built them).
7. Check the venue codes the panel prints against what you bought.
8. Check the permission words: a closed market must say `subscribed — waiting for the first book update`,
   never `no depth subscription on the IBKR account`.
9. Open a fourth stock: the oldest one drops, with `depth limit reached (3 symbols) — oldest dropped`.
10. You quit and restart the Gateway: the words appear, then the book comes back by itself.

What we find goes into `docs/orderflow/depth_book.md` (the day-one sheet).

## 13. Cost, and how to stop

- To stop paying: in IBKR's Client Portal, open your market data subscriptions and unsubscribe the depth package.
  Confirm the exact steps, and when billing stops, on IBKR's page.
- After that, the panel says: `no depth subscription on the IBKR account`.
- To turn the panel off for good, tell me. It is one setting back to the fake feed, or removing the service.
