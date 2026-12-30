import concurrent.futures
import hashlib
import hmac
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pilot_payments as pp


class Fake:
    live=False

    def __init__(self):
        self.keys=[]
        self.data={}
        self.obj={}
        self.dropped=False

    def create(self, data, key):
        self.keys.append(key)
        self.data=data
        self.obj=dict(object="checkout.session",id="cs_test_example",currency="usd",payment_status="unpaid",
                      metadata={k:data["metadata["+k+"]"] for k in ("plan","cycle","terms")},
                      status="open", client_reference_id=data["client_reference_id"],mode="payment",
                      amount_total=int(data["line_items[0][price_data][unit_amount]"]),livemode=False,
                      url="https://checkout.stripe.com/c/pay/example")
        if self.dropped:
            self.dropped=False
            raise pp.RetryLater()
        return self.obj

    def retrieve(self, _):
        return self.obj


class PaymentTest(unittest.TestCase):
    def setUp(self):
        self.dir=tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.db=Path(self.dir.name)/"var"/"receipts.sqlite"
        self.now=1800000000
        self.secret=os.urandom(32)
        self.ref="ab"*16
        self.f=Fake()
        self.book=pp.Book(self.db,self.f,clock=lambda:self.now)
        self.app=pp.application(self.book,self.secret)

    def issue(self,plan="voice",approved=True):
        return self.book.issue(self.ref,plan,"monthly","https://example.org",approved)

    def paid(self):
        self.issue()
        self.f.obj.update(payment_status="paid",status="complete",payment_intent="pi_example")

    def packet(self,kind="checkout.session.completed",eid="evt_first",changes=None,ts=None):
        raw=json.dumps(dict(type=kind,id=eid,livemode=False,data={"object":{**self.f.obj,**(changes or {})}})).encode()
        stamp=str(self.now if ts is None else ts)
        sig=hmac.digest(self.secret,stamp.encode()+b"."+raw,"sha256").hex()
        return raw,"t="+stamp+",v1="+sig

    def emit(self,*a,**kw):
        return self.book.receive(*self.packet(*a,**kw),self.secret)

    def test_operator_approval_required(self):
        for bad in (False,1,"yes"):
            with self.assertRaises(pp.Refused):self.issue(approved=bad)
        self.assertFalse(self.f.keys)

    def test_no_automatic_billing(self):
        self.issue()
        self.assertEqual(self.f.data["mode"],"payment")
        self.assertEqual(self.f.data["line_items[0][price_data][unit_amount]"],"50000")
        self.assertNotIn("subscription_data",str(self.f.data))

    def test_no_free_form_order_ids(self):
        self.ref="plain name"
        with self.assertRaises(pp.Refused):self.issue()

    def test_age_and_changed_terms_prevent_reissue(self):
        self.issue()
        with self.assertRaises(pp.Refused):self.issue("bundle")
        self.now+=23*3600
        with self.assertRaises(pp.Refused):self.issue()

    def test_timeout_retry_same_key(self):
        self.f.dropped=True
        with self.assertRaises(pp.RetryLater):self.issue()
        self.assertEqual(self.book.summary(),{"creating":1})
        self.issue()
        self.assertEqual(len(set(self.f.keys)),1)
        self.assertEqual(self.book.summary(),{"open":1})

    def test_unknown_session_before_bind_is_retryable(self):
        self.f.dropped=True
        with self.assertRaises(pp.RetryLater):self.issue()
        with self.assertRaises(pp.RetryLater):self.emit()

    def test_normal_payment_and_duplicate(self):
        self.paid()
        self.assertEqual(self.emit(),"paid_review")
        self.assertEqual(self.emit(),"duplicate")
        self.assertEqual(self.emit(eid="evt_next"),"unchanged")
        self.assertEqual(self.book.summary(),{"paid_review":1})
        with self.assertRaises(pp.Refused):self.issue()

    def test_parallel_deliveries(self):
        self.paid()
        with concurrent.futures.ThreadPoolExecutor(6) as pool:
            receipts=list(pool.map(lambda i:self.emit(eid="evt_unique"+str(i)),range(18)))
        self.assertEqual(receipts.count("paid_review"),1)
        self.assertEqual(receipts.count("unchanged"),17)

    def test_stale_and_future(self):
        self.paid()
        for shift in (-301,301):
            with self.assertRaises(pp.Refused):self.emit(ts=self.now+shift)
        self.assertEqual(self.book.summary(),{"open":1})

    def test_hmac_rejects_reformatted_body(self):
        self.paid()
        raw,signature=self.packet()
        with self.assertRaises(pp.Refused):self.book.receive(raw+b" ",signature,self.secret)
        with self.assertRaises(pp.Refused):self.book.receive(raw,signature+",t="+str(self.now),self.secret)
        with self.assertRaises(pp.Refused):self.book.receive(raw,signature,os.urandom(32))
        self.assertEqual(self.book.receive(raw,"v1="+"0"*64+",other=a,"+signature,self.secret),"paid_review")

    def test_binding_checked(self):
        self.paid()
        for key,v in dict(livemode=True,currency="eur",amount_total=49900,mode="subscription",
                          payment_status="unpaid",metadata={},id="cs_test_other",payment_intent="pi_other",
                          client_reference_id="cc"*16,status="open").items():
            with self.subTest(key=key),self.assertRaises(pp.Refused):self.emit(changes={key:v})
        self.assertEqual(self.book.summary(),{"open":1})

    def test_provider_recheck(self):
        self.paid()
        p=self.packet()
        self.f.obj["amount_total"]=1
        with self.assertRaises(pp.Refused):self.book.receive(*p,self.secret)
        self.assertEqual(self.book.summary(),{"open":1})

    def test_expired_cannot_activate(self):
        self.issue()
        self.f.obj.update(status="expired")
        self.assertEqual(self.emit("checkout.session.expired"),"expired")
        with self.assertRaises(pp.Refused):self.issue()
        self.assertEqual(self.emit(eid="evt_late"),"unchanged")

    def test_refund_first_is_sticky(self):
        self.paid()
        self.emit("charge.refunded","evt_refund")
        self.assertEqual(self.emit(),"hold")
        self.assertEqual(self.book.summary(),{"hold":1})

    def test_dispute_after_paid_is_sticky(self):
        self.paid()
        self.emit()
        self.emit("charge.dispute.created","evt_dispute")
        self.assertEqual(self.emit(eid="evt_late"),"unchanged")
        self.assertEqual(self.book.summary(),{"hold":1})

    def test_no_raw_event_data_in_database(self):
        self.paid()
        self.emit(changes={"customer_details":{"name":"UNRELATED_PRIVATE_CUSTOMER_MARKER"}})
        self.assertNotIn(b"UNRELATED_PRIVATE_CUSTOMER_MARKER",self.db.read_bytes())
        self.assertNotIn(b"https://checkout",self.db.read_bytes())

    def test_deposit_credit_conservation(self):
        for plan in pp.CATALOG['plans']:
            for cycle in ("monthly","annual"):
                q=pp.fields(plan,cycle)
                self.assertEqual(q["setup_remaining"]+q["service"]-q["service_credit"],q["first_invoice"])
                self.assertGreaterEqual(q["setup_remaining"],0)
        self.assertEqual(pp.fields("voice","monthly")["first_invoice"],29800)

    def test_neutral_return_route(self):
        self.issue()
        replies=[]
        self.app(dict(REQUEST_METHOD="GET",PATH_INFO="/pilot/return"),lambda s,h:replies.append(s))
        self.assertEqual(replies,["200 OK"])
        self.assertEqual(self.book.summary(),{"open":1})

    def test_wsgi_endpoint(self):
        self.paid()
        raw,sig=self.packet()
        for sign,size,want in [("",len(raw),"400"),(sig,9999999,"413"),(sig,len(raw),"200")]:
            results=[]
            resp=self.app({"REQUEST_METHOD":"POST","PATH_INFO":"/stripe/webhook","wsgi.input":io.BytesIO(raw),
                           "HTTP_STRIPE_SIGNATURE":sign,"CONTENT_LENGTH":str(size)},lambda s,h:results.append(s))
            self.assertTrue(results[0].startswith(want))
            self.assertNotIn(self.ref.encode(),resp[0])

    def test_live_gate(self):
        with patch.dict(os.environ,{"LUX_MODE":"live"},clear=True):
            with self.assertRaises(pp.Refused):pp.from_env()
        with self.assertRaises(pp.Refused):pp.Stripe("test",live=True)
        self.issue()
        self.f.live=True
        with self.assertRaises(pp.Refused):self.book.summary()

    def test_checkout_host_allowlist(self):
        for url in ("http://checkout.stripe.com/", "https://checkout.stripe.com.example.org/", "https://example.org/"):
            with self.assertRaises(pp.Refused):pp.https(url,True)

    def test_nonexistent_or_malformed_callback(self):
        for raw in [b'a',b'',b'{}']:
            with self.assertRaises(pp.Refused):self.book.receive(raw,'',self.secret)
        self.assertEqual(self.book.summary(),{})


if __name__=="__main__":
    unittest.main()
