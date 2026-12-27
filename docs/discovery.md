# Discovery note: NDR rescue pilot

Sources: the client brief, the kick-off call transcript, 2,000 sandbox NDR events and 300 sample
conversations in pilot pack v1.1. We have not interviewed customers or watched the desk at work.

## The problem

About 18% of cash-on-delivery shipments fail on the first attempt. That failure is called an NDR
(non-delivery report). When it is not fixed, the parcel goes back to the seller (RTO, return to origin),
which costs the brand ₹150 to ₹200. Brands are leaving Dellivery over their RTO rates.

## Users

| Who | What they need |
|---|---|
| **Customer** | To fix the delivery in a few messages, in their own language, and to be left alone after STOP |
| **NDR desk** (40 people in Gurugram, led by Fatima) | To see every conversation, step in, and handle only the cases that need a person |
| **Head of last-mile operations** (Ritu) | Rescues, time to resolve, and cost per rescued shipment |
| **TMS team, couriers, brands** | No double bookings, at most 30 requests a minute, no promises of money |

## Today's process

The courier records a reason in the TMS. The desk then phones customers from a spreadsheet and reaches
about 35% of them, usually after the parcel is already marked for return. The delay is the main problem:
many failures can be fixed, but the call comes too late.

**What the sample data shows** (2,000 events)

| Reason | Share | What usually fixes it |
|---|---|---|
| Customer not reachable | 38% | A new slot |
| Address issue | 23% | House number, landmark and PIN code |
| Future delivery requested | 14% | A new slot |
| Customer refused | 13% | Often nothing: confirm the return and end politely |
| Cash not ready | 12% | Switch to prepaid, or a new slot |

About 31% of events have no preferred language, so the agent must work it out from the reply.

## Success metrics

| Metric | Today | Target after 4 weeks | How it is measured |
|---|---|---|---|
| RTO rate on pilot brands | 31% | Below 24% | Returned ÷ shipped, from the TMS |
| Re-attempt success | Not given | Above 70% | Delivered ÷ re-attempts, from the TMS |
| Median time to resolve | Not given | Under 2 hours | Conversation start to recorded outcome |
| Contacted within 30 minutes | Not given | Every NDR customer | First message time minus failure time |
| Cost per rescue | Not given | Under ₹10 | Message cost ÷ rescued shipments |

The dashboard calls a shipment **rescued** when the TMS confirms a new slot. That is an early sign, not a
delivery. The first two metrics need courier results, which the sandbox does not provide.

**Week 1 of a real rollout:** share contacted within 30 minutes, reply rate by language, share of
rescues actually delivered, wrong or duplicate bookings (target: zero), messages after STOP (target:
zero), and share handed to the desk, against a comparison group handled the old way.

## Scope

**In the pilot**

- All five failure reasons, in English, Hindi, Hinglish and Tamil
- New slot, corrected address with PIN code check, landmark, switch to prepaid, confirmed return
- Read-back and a clear yes before any change; one reminder; STOP; polite ending on abuse
- TMS write-back, shipment timeline, live desk with takeover, metrics

**Not in the pilot, and why**

- **Real WhatsApp or SMS, always-on hosting:** need approval or payment. A web chat proves the workflow.
- **An AI model for understanding:** rules handled every scored sample, cost nothing and keep customer
  data on our server. Their weak point is unusual wording.
- **Voice calls and settings for each brand:** chat had to be reliable first, with one safe set of rules.
- **TMS webhook:** Karan said it drops events, so we poll.

## Risks

- **A parcel is booked twice:** one key per change, one conversation turn at a time per shipment, and a
  database rule allowing one booking per failure.
- **The TMS saves a change but its reply is lost:** retry with the same key; say "done" only on proof.
- **A message is misunderstood:** read back and ask for a yes; unclear cases go to the desk.
- **Someone promises money:** fixed reply wording; desk messages about refunds or discounts are blocked.
- **Private data leaks:** encrypted in our database, left out of logs, not sent to any AI service.

## Questions for the client

1. Which brands are in the pilot, and how many failures a day do they have?
2. What are the contact hours and reminder delay? We assumed 9:00 to 21:00 and 60 minutes.
3. Can we get courier results after a re-attempt, to measure real deliveries?
4. Should STOP cover every brand or only one? We apply it to every order with that phone number.
