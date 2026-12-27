# The operations dashboard

Open `/ops` and sign in with the desk password. Judges have [their own login](../README.md#test-logins),
which cannot reveal phone numbers.

| To do this | Do this |
|---|---|
| Try a full demo | **Add a test delivery**, press **Start conversation** (between 9:00 and 21:00 the agent also starts by itself, usually within a minute), then **Open the customer's chat page** |
| Find work | Set Status to **Needs attention** |
| Step in | Open a shipment and choose **Take over**. The agent then stays silent, except for STOP |
| Hand it back | **Give back to agent** continues at the question that was open |

## Rules the app applies

- **First message:** to deliveries that failed in the last 30 minutes, between 9:00 and 21:00 India time.
- **Reminder:** one, after 60 minutes without a reply. After another 60 minutes the desk gets it.
  The brief gives no delay or hours, so these are our choices and can be changed in the settings.
- **STOP:** covers every order with the same phone number, and also blocks the desk.
  Every delivery created in the TMS sandbox has the *same* phone number. After saying STOP to one of
  our own test deliveries, later ones cannot be contacted. That is correct behaviour, not a fault.
  Conversations started through the evaluation API apply STOP to that shipment only, for this reason.
- **Desk messages** that mention refunds, discounts or free delivery are not sent.
- Phone numbers are hidden. Showing one is recorded.

## What the numbers mean

- **Rescued:** the TMS confirmed a new delivery slot. It does not mean the parcel has been delivered.
- **Cost per rescue:** messages sent x `MESSAGE_COST_INR`, divided by rescues. It is ₹0 now because
  our chat page is free and no AI model is used. It excludes hosting.

## Analytics

Open **Analytics** at the top of the dashboard. Every number is counted from the database when the
page opens. Choose a period, or your own dates: they select deliveries by the day they *failed*, in
India time, and every number on the page then describes those deliveries.

- **Customers contacted:** failed deliveries with a conversation in which a message was sent.
- **Resolved conversations:** rescued, returned, stopped by the customer, already settled, or closed
  by staff.
- **Rescue percentage:** rescued deliveries divided by customers contacted.
- **Average time to resolution:** from the start of a conversation to its recorded result.
  Conversations without a recorded result time, such as those staff closed by hand, are left out.
- **Unavailable** or **–** means there is nothing to calculate from. It is not zero.

Each failed delivery counts once, by its latest conversation. Website demo chats are left out.

## How it reaches customers

Customers use our web chat page. WhatsApp and SMS are not connected, so in this version somebody has
to send the customer their chat link.

## When a rescued parcel fails again

The agent contacts the customer again and can book one new slot for each failure. The customer's
existing chat link opens the new conversation, and the shipment page keeps the history of both.
It leaves the parcel to the desk if a person already has it, or if an earlier change is unconfirmed.
The TMS sandbox cannot make the same parcel fail twice, so this is tested only with our stand-in TMS.
