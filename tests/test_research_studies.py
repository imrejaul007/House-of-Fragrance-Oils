import os
import json
import unittest
import uuid
from unittest.mock import patch
from datetime import date
from app import app
from research_studies import observations
from werkzeug.exceptions import BadRequest

class StudyValidation(unittest.TestCase):
    def test_observations(self):
        row={"sample":"coded","metric":"Mass","unit":"g","value":"1.2"}
        self.assertEqual(observations(json.dumps([row])),[row])
        for data in ([],[dict(row,value="NaN")],[dict(row,value="1e999")],[dict(row,value=2)],[dict(row,extra="private")]):
            with self.assertRaises(BadRequest):observations(json.dumps(data))

@unittest.skipUnless(os.environ.get("RUN_DB_TESTS")=="1" and os.environ.get("PGDATABASE","").endswith("_test"),"disposable DB only")
class StudyWorkflow(unittest.TestCase):
    def test_publication_and_withdrawal(self):
        from database import db
        from manage import migrate
        migrate()
        key=uuid.uuid4().hex
        with db() as c:
            a=c.execute("INSERT INTO staff(email,password_hash) VALUES(%s,'fixture') RETURNING id",(key+"-a@example.invalid",)).fetchone()["id"]
            b=c.execute("INSERT INTO staff(email,password_hash) VALUES(%s,'fixture') RETURNING id",(key+"-b@example.invalid",)).fetchone()["id"]
        client=app.test_client()
        with client.session_transaction() as s:s.update(staff=a,ops_csrf="fixture-token")
        payload=dict(csrf="fixture-token",slug=key,title="CI study fixture",abstract="Test only",topic="Candle testing",author="CI author",conducted_on=date.today().isoformat(),materials="Fixture",method="Fixture",results="Fixture",limitations="Fixture only",references="Fixture",evidence_reference="PRIVATE-FIXTURE",dataset=json.dumps([dict(sample="A",metric="mass",unit="g",value="1.2")]),confirm="yes")
        r=client.post("/staff/studies/",data=payload,base_url="https://localhost")
        self.assertEqual(r.status_code,303)
        path=r.location
        public="/research/studies/"+key+"/"
        self.assertEqual(client.get(public).status_code,404)
        approval=dict(csrf="fixture-token",action="publish",reviewer="CI reviewer",confirm="yes")
        self.assertEqual(client.post(path,data=approval,base_url="https://localhost").status_code,409)
        with client.session_transaction() as s:s["staff"]=b
        self.assertEqual(client.post(path,data=approval,base_url="https://localhost").status_code,303)
        with patch.dict(os.environ,PUBLIC_SITE="1",PUBLIC_ORIGIN="https://localhost"):
            response=client.get(public,base_url="https://localhost")
            self.assertEqual(response.status_code,200)
            self.assertIn(b"ScholarlyArticle",response.data)
            self.assertNotIn(b"PRIVATE-FIXTURE",response.data)
            self.assertNotIn("X-Robots-Tag",response.headers)
            self.assertEqual(client.get(public+"data.json",base_url="https://localhost").json["observations"][0]["value"],"1.2")
            self.assertIn(public.encode(),client.get("/sitemaps/studies-1.xml",base_url="https://localhost").data)
            from discovery_mcp import TOOLS
            api=client.get("/api/discovery/v1/studies?q=CI",base_url="https://localhost").json
            self.assertTrue(any(i["url"].endswith(public) for i in api["items"]))
            self.assertNotIn("PRIVATE-FIXTURE",json.dumps(api))
            rpc=client.post("/api/mcp",json={"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"search_studies","arguments":{"query":"CI"}}},base_url="https://localhost").json
            self.assertEqual(json.loads(rpc["result"]["content"][0]["text"]),api)
        self.assertEqual(client.post(path,data=dict(csrf="fixture-token",action="withdraw",reason="Fixture cleanup"),base_url="https://localhost").status_code,303)
        self.assertEqual(client.get(public).status_code,404)
        self.assertEqual(client.get(public+"data.json").status_code,404)
