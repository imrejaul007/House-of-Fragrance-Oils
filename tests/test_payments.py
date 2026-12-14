import hashlib,hmac,unittest
from payments import signed
class WebhookSignatureTest(unittest.TestCase):
    def test_signature(self):
        secret='whsec_fixture';payload=b'{"test":true}';stamp=1000
        sig=hmac.new(secret.encode(),b'1000.'+payload,hashlib.sha256).hexdigest()
        header='t=1000,v1='+sig
        self.assertTrue(signed(payload,header,secret,now=1000))
        self.assertFalse(signed(payload+b'!',header,secret,now=1000))
        self.assertFalse(signed(payload,header,secret,now=1301))
        self.assertFalse(signed(payload,'bad',secret,now=1000))
