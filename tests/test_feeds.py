import datetime,hashlib,pathlib,tempfile,time,unittest
from unittest.mock import patch
from research.feeds import FEEDS,parse
from research.sources import candidates
from research import server
from tools.check_image_sources import verify

class FeedTests(unittest.TestCase):
    def test_feed_extracts_only_bounded_items_without_following_declared_entities(self):
        raw=b'<rss><channel><item><title>News</title><link>https://www.bbc.co.uk/news/articles/a</link><pubDate>Tue, 27 Oct 2026 15:01:27 GMT</pubDate><description>Reported facts</description></item></channel></rss>'
        items=parse(raw,FEEDS[0]);self.assertEqual(items[0]['title'],'News');self.assertEqual(items[0]['feed_url'],FEEDS[0])
        hostile='<!DOCTYPE rss [<!ENTITY x SYSTEM "http://127.0.0.1/">]><rss><channel>&x;</channel></rss>'
        for encoding in ('utf8','utf16'):
            with self.assertRaises(ValueError):parse(hostile.encode(encoding),FEEDS[0])
        with self.assertRaises(ValueError):parse(raw,'http://127.0.0.1/feed')
    def test_search_results_cannot_spoof_publisher_feed_scope_or_dates(self):
        result={'url':'https://www.bbc.co.uk/news/articles/a','feed_url':FEEDS[0],'feed_published_at':datetime.datetime.now(datetime.timezone.utc).isoformat()}
        ordinary,_=candidates([result],'news','day',region='GB')
        trusted,_=candidates([result],'news','day',region='GB',trusted_feed=True)
        self.assertEqual(ordinary[0]['geographic_scope'],'unknown');self.assertEqual(ordinary[0]['date_basis'],'unknown')
        self.assertEqual(trusted[0]['geographic_scope'],'GB');self.assertEqual(trusted[0]['date_basis'],'publisher_feed')
    def test_headlines_work_with_search_unavailable_and_duplicate_publishers_are_not_counted_twice(self):
        now=datetime.datetime.now(datetime.timezone.utc).isoformat()
        items=[{'url':'https://www.bbc.co.uk/news/articles/'+name,'title':name,'content':'A publisher summary','feed_url':FEEDS[0],'feed_published_at':now} for name in ('one','two')]
        items.append({'url':'https://www.theguardian.com/uk-news/2026/oct/28/story','title':'Three','content':'A report','feed_url':FEEDS[1],'feed_published_at':now})
        def reader(url,*args):return {'url':url,'text':'A readable article excerpt. '*15,'page_published_at':now,'untrusted':True}
        with patch.object(server,'headlines',return_value=(items,[{'source':'publisher_feed','ok':True}])),patch.object(server,'search_json') as search,patch.object(server,'read_page',side_effect=reader),patch.object(server,'resolve_public',return_value=['93.184.215.14']):
            result=server.research('web_search',{'query':'Latest UK headlines','purpose':'news','region':'GB','news_scope':'headlines'})
        search.assert_not_called();self.assertTrue(result['ok']);self.assertEqual(len(result['sources']),3)
        self.assertEqual(result['coverage']['publisher_count'],2);self.assertEqual(result['coverage']['read_excerpt_count'],2)
    def test_topic_and_general_searches_never_substitute_broad_headlines(self):
        with patch.object(server,'headlines') as feeds,patch.object(server,'search_json',return_value={'results':[]}):
            for purpose in ('general','news'):
                result=server.research('web_search',{'query':'specific documentation','purpose':purpose,'region':'GB','news_scope':'topic'})
                self.assertFalse(result['ok'])
        feeds.assert_not_called()
    def test_candidate_image_check_detects_same_size_content_change_and_unsafe_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            root=pathlib.Path(directory);(root/'policy.json').write_bytes(b'1')
            expected={'policy.json':hashlib.sha256(b'1').hexdigest()};self.assertEqual(verify(root,expected),1)
            (root/'policy.json').write_bytes(b'2')
            with self.assertRaisesRegex(RuntimeError,'differs'):verify(root,expected)
            with self.assertRaises(RuntimeError):verify(root,{'../outside':'x'})

if __name__=='__main__':unittest.main()
