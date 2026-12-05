import datetime,json,unittest,urllib.parse
from unittest.mock import patch
from research.sources import publisher,candidates,dates,geography
from research.metadata import read_metadata
from research import server

NOW=datetime.datetime(2026,10,27,18,tzinfo=datetime.timezone.utc)
def article(host,path='/news/articles/story',date=None):return {'url':'https://'+host+path,'title':'Reported story','content':'A search snippet','publishedDate':date}

class SourcePolicyTests(unittest.TestCase):
    def test_real_publishers_are_grouped_and_lookalike_domains_are_rejected(self):
        self.assertEqual(publisher('https://www.bbc.com/news/articles/one')['publisher_id'],publisher('https://www.bbc.co.uk/news/articles/two')['publisher_id'])
        for url in ('https://bbc.co.uk.evil.example/news/articles/x','https://facebook.com/BBCNews','https://cpa.co.uk/news/articles/x','https://thepaperboy.com/front-pages/uk','https://www.bbc.co.uk/programmes/example','https://news.sky.com/uk','https://user:pass@bbc.com/news/articles/x'):
            self.assertIsNone(publisher(url),url)
    def test_official_statement_is_labelled_separately_from_a_newsroom(self):
        self.assertEqual(publisher('https://www.gov.uk/government/news/example')['source_class'],'official_statement')
        chosen,_=candidates([{'url':'https://www.gov.uk/government/news/routine-notice'}],'news','day',NOW);self.assertEqual(chosen,[])
    def test_old_and_future_news_are_excluded_without_inventing_unknown_dates(self):
        results=[article('bbc.com',date='2020-01-01'),article('bbc.com','/news/articles/future','2030-01-01'),article('bbc.com','/news/articles/current','2026-10-27T12:00:00Z'),article('news.sky.com','/story/unknown')]
        selected,excluded=candidates(results,'news','day',NOW)
        self.assertEqual(len(selected),2);self.assertEqual(excluded,2)
        self.assertEqual(selected[1]['freshness'],'unknown');self.assertIsNone(selected[1]['published_at'])
    def test_general_search_keeps_official_docs_and_original_order(self):
        results=[{'url':'https://docs.searxng.org/dev/search_api.html','title':'Official docs'},{'url':'https://example.org/blog','publishedDate':'2026-10-27'}]
        selected,_=candidates(results,'general','any',NOW);self.assertEqual(selected[0]['url'],results[0]['url'])
    def test_live_page_may_use_its_reported_recent_update(self):
        value=dates({'search_published_at':'2026-10-20','page_updated_at':'2026-10-27T13:00:00Z'},'day',NOW)
        self.assertEqual(value['freshness'],'within_requested_window');self.assertEqual(value['date_basis'],'page_metadata')
    def test_new_metadata_does_not_treat_related_articles_as_the_main_article(self):
        raw=b'''<title>Article title</title><meta property="article:published_time" content="2026-10-27T12:00:00Z"><script type="application/ld+json">{"@type":"NewsArticle","dateModified":"2026-10-27T15:00:00Z","isAccessibleForFree":false,"articleSection":"Opinion"}</script>'''
        value=read_metadata(raw);self.assertEqual(value['page_title'],'Article title');self.assertTrue(value['access_restricted']);self.assertEqual(value['reported_section'],'Opinion')
        self.assertEqual(value['page_updated_at'],'2026-10-27T15:00:00Z')
    def test_bbc_reportage_subtype_exposes_dates_instead_of_marking_it_undated(self):
        value=read_metadata(b'<script type="application/ld+json">{"@type":"ReportageNewsArticle","datePublished":"2026-10-27T01:00:02.227Z","dateModified":"2026-10-27T05:23:03.503Z"}</script>')
        self.assertEqual(value['page_published_at'],'2026-10-27T01:00:02.227Z');self.assertEqual(value['reported_article_type'],'ReportageNewsArticle')
    def test_query_modifiers_and_unknown_search_modes_are_rejected(self):
        for arguments in ({'query':'!! localhost'},{'query':'hi','purpose':'bypass'},{'query':'hi','time_range':'forever'}):
            with self.assertRaises(ValueError):server.validate('web_search',arguments)
    def test_fresh_australian_live_blog_cannot_outrank_uk_articles_for_gb_scope(self):
        results=[article('www.theguardian.com','/australia-news/live/2026/oct/28/story','2026-10-27T17:59:00Z'),article('www.bbc.co.uk','/news/articles/a'),article('www.theguardian.com','/uk-news/2026/oct/27/uk-story')]
        chosen,_=candidates(results,'news','day',NOW,region='GB')
        self.assertEqual(chosen[0]['geographic_scope'],'GB');self.assertEqual(len(chosen),2)
        worldwide,_=candidates(results,'news','day',NOW,region='any')
        self.assertEqual(len(worldwide),3);self.assertEqual(worldwide[0]['geographic_scope'],'other')
    def test_a_uk_domain_alone_never_establishes_story_geography(self):
        self.assertEqual(geography({'url':'https://www.bbc.co.uk/news/articles/a','publisher_id':'bbc'}),'unknown')
        self.assertEqual(geography({'url':'https://www.bbc.co.uk/news/articles/a','publisher_id':'bbc','reported_section':'Scotland'}),'GB')
        self.assertEqual(geography({'url':'https://www.theguardian.com/us-news/2026/oct/27/a','publisher_id':'guardian'}),'other')

class SourceRetrievalTests(unittest.TestCase):
    def fixture(self):
        return [article('facebook.com'),article('cpa.co.uk'),article('www.bbc.co.uk'),article('www.bbc.com','/news/articles/duplicate'),article('www.theguardian.com','/politics/2026/oct/27/story'),article('news.sky.com','/story/reported-story')]
    def reader(self,url,*args):return {'url':url,'text':'A readable reported article excerpt. '*12,'page_published_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'untrusted':True}
    def test_failed_news_category_falls_back_to_filtered_diverse_publishers(self):
        calls=[]
        def search(query,category,window,timeout):
            calls.append(category);return {'results':[],'unresponsive_engines':[['news engine','failed']]} if category=='news' else {'results':self.fixture()}
        with patch.object(server,'search_json',side_effect=search),patch.object(server,'read_page',side_effect=self.reader),patch.object(server,'resolve_public',return_value=['93.184.215.14']):
            result=server.research('web_search',{'query':'UK stories','purpose':'news','time_range':'day'})
        self.assertTrue(result['ok']);self.assertEqual(calls,['news','general']);self.assertTrue(result['coverage']['fallback_used'])
        self.assertEqual(result['coverage']['publisher_count'],3);self.assertEqual(result['coverage']['read_excerpt_count'],2)
        self.assertEqual({source['publisher_id'] for source in result['sources']},{'bbc','guardian','sky'})
    def test_no_eligible_sources_is_a_failure_not_an_unfiltered_downgrade(self):
        with patch.object(server,'search_json',return_value={'results':[article('facebook.com'),article('cpa.co.uk')]}),patch.object(server,'read_page') as read:
            result=server.research('web_search',{'query':'UK stories','purpose':'news'})
        self.assertFalse(result['ok']);self.assertEqual(result['sources'],[]);read.assert_not_called()
    def test_redirected_commercial_content_is_not_used_as_a_newsroom_article(self):
        def redirect(url,*args):return {'url':'https://cpa.co.uk/roundup','text':'Unrelated commercial page '*30}
        with patch.object(server,'search_json',return_value={'results':[article('www.bbc.co.uk')]}),patch.object(server,'read_page',side_effect=redirect),patch.object(server,'resolve_public',return_value=['93.184.215.14']):
            result=server.research('web_search',{'query':'UK stories','purpose':'news'})
        self.assertTrue(result['ok']);self.assertFalse(result['sources'][0]['page_read']);self.assertNotIn('text',result['sources'][0]);self.assertIn('snippet',result['sources'][0])
    def test_redirect_to_official_statement_is_not_mislabelled_as_a_newsroom(self):
        def redirect(url,*args):return {'url':'https://www.gov.uk/government/news/routine-notice','text':'An official statement '*30}
        with patch.object(server,'search_json',return_value={'results':[article('www.bbc.co.uk')]}),patch.object(server,'read_page',side_effect=redirect),patch.object(server,'resolve_public',return_value=['93.184.215.14']):
            result=server.research('web_search',{'query':'UK stories','purpose':'news'})
        self.assertFalse(result['sources'][0]['page_read']);self.assertEqual(result['sources'][0]['source_class'],'newsroom_article');self.assertNotIn('text',result['sources'][0])
    def test_gb_search_adds_date_window_and_uk_sections_but_leaves_general_query_alone(self):
        queries=[]
        def search(query,*args):queries.append(query);return {'results':[]}
        with patch.object(server,'search_json',side_effect=search):
            server.research('web_search',{'query':'latest stories','purpose':'news','region':'GB'})
            server.research('web_search',{'query':'official docs','purpose':'general','region':'any'})
        self.assertIn('United Kingdom',queries[0]);self.assertIn(datetime.datetime.now(server.ZoneInfo('Europe/London')).date().isoformat(),queries[0]);self.assertIn('site:theguardian.com/uk-news',queries[1]);self.assertEqual(queries[2],'official docs')
    def test_page_metadata_can_exclude_a_foreign_story_even_on_a_uk_domain(self):
        def reader(url,*args):return {**self.reader(url),'reported_section':'Australia'}
        with patch.object(server,'search_json',return_value={'results':[article('www.bbc.co.uk')]}),patch.object(server,'read_page',side_effect=reader),patch.object(server,'resolve_public',return_value=['93.184.215.14']):
            result=server.research('web_search',{'query':'UK stories','purpose':'news','region':'GB'})
        self.assertFalse(result['ok']);self.assertEqual(result['sources'],[])

if __name__=='__main__':unittest.main()
