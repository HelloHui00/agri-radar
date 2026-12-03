"""Isolated unit tests. Never opens or mutates the production SQLite file."""
import os, sys, sqlite3, datetime as dt, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "scripts"))
import intelligence as radar


class RadarTests(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(":memory:")
        self.c.row_factory = sqlite3.Row
        self.c.executescript("""
        CREATE TABLE items (id INTEGER PRIMARY KEY,title TEXT,url TEXT UNIQUE,
          source_name TEXT,source_tags TEXT,published TEXT,summary TEXT,
          base_weight REAL,score REAL,shown INTEGER DEFAULT 0);
        CREATE TABLE meta (k TEXT PRIMARY KEY,v TEXT);
        INSERT INTO meta VALUES ('last_run_at','test-time');
        """)

    def tearDown(self):
        self.c.close()

    def add(self, i, title, url, date, shown=0):
        self.c.execute("INSERT INTO items VALUES(?,?,?,?,?,?,?,?,?,?)",
            (i,title,url,f"Source {i}",'["journal"]',date,"summary",3,3,shown))

    def test_canonical_url_removes_tracking_and_fragment(self):
        self.assertEqual(radar.canonical_url("HTTPS://Example.COM/a/?utm_source=x&id=1#top"),
                         "https://example.com/a?id=1")

    def test_title_similarity_ignores_publisher_suffix(self):
        self.assertGreaterEqual(radar.similarity("华南水稻洪涝监测 - 某媒体",
                                "华南水稻洪涝监测 - 另一媒体"), .88)

    def test_merge_chain_and_unrelated_story(self):
        now=dt.datetime.now(dt.timezone.utc).isoformat()
        def item(i,title,url):
            return {"id":i,"title":title,"url":url,"canonical_url":radar.canonical_url(url),
                    "source":str(i),"published":now,"score":3,"summary":"","selected":False}
        events=radar.cluster_items([
            item(0,"广西甘蔗干旱监测","https://a.example/a"),
            item(1,"广西甘蔗干旱监测 - 某媒体","https://a.example/a?utm_source=rss"),
            item(2,"修改后的标题","https://a.example/a"),
            item(3,"海南南繁育种取得新进展","https://d.example/other")])
        self.assertEqual(len(events),2)
        self.assertEqual(len(events[0]["items"]),3)
        self.assertEqual(events[0]["public" if "public" in events[0] else "merge_log"][0]["reason"],"canonical_url")

    def test_dates_candidates_and_selection_are_independent(self):
        now=dt.datetime.now(dt.timezone.utc)
        self.add(1,"one","https://b.example/1",now.isoformat())
        self.add(2,"different story","https://b.example/2",now.isoformat())
        self.add(3,"old selected","https://b.example/3",
                 (now-dt.timedelta(days=15)).isoformat(),shown=1)
        self.add(4,"ancient","https://b.example/4","2020-01-01",shown=1)
        self.add(5,"undated","https://b.example/5","")
        self.c.commit()
        out=radar.export_payload(self.c,now=now)
        recent=out["candidate_metrics"]["reports"]
        self.assertEqual(recent,2)
        self.assertEqual(out["metrics"]["selected"],1)
        self.assertEqual(out["window"]["undated_excluded"],1)
        self.assertFalse(any(e["title"]=="undated" for e in out["events"]))
        self.assertEqual(self.c.execute("SELECT count(*) FROM items WHERE shown=0").fetchone()[0],3)

    def test_empty_database_is_an_honest_empty_state(self):
        out=radar.export_payload(self.c)
        self.assertEqual(out["events"],[])
        self.assertEqual(out["candidate_metrics"]["reports"],0)
        self.assertEqual(out["metrics"]["selected"],0)


if __name__ == "__main__":
    unittest.main()
