import unittest
from tools.update_research_sources import promote
from tools.probe_source_quality import validate_cases
from grevmind.research import ResearchClient,source_links

class SourceUpdateTests(unittest.TestCase):
    def test_only_fixed_private_candidate_endpoint_is_allowed(self):
        ResearchClient('http://research-candidate:8003','x'*32)
        for url in ('http://research-candidate.evil:8003','http://192.168.1.2:8003','https://example.org'):
            with self.assertRaises(ValueError):ResearchClient(url,'x'*32)
    def test_post_promotion_health_failure_restores_both_previous_images(self):
        calls=[];health_calls=[]
        def run(*args):calls.append(args)
        def health(name):
            health_calls.append(name)
            if len(health_calls)==1:raise RuntimeError('Candidate unhealthy')
        with self.assertRaisesRegex(RuntimeError,'Candidate unhealthy'):
            promote(run,['docker','compose'],{'core':'old-core','research':'old-research'},{'core':'new-core','research':'new-research'},health)
        self.assertIn(('docker','image','tag','old-core','grevmind-core:rework'),calls)
        self.assertIn(('docker','image','tag','old-research','grevmind-research:local'),calls)
        self.assertEqual(calls[-1],('docker','compose','up','-d','--no-deps','--pull','never','research','core'))
        self.assertEqual(health_calls[-2:],['grevmind-core','grevmind-research'])
        self.assertFalse(any('llama' in call or 'discord' in call or 'search' in call for call in calls))
    def test_failed_tag_operation_also_restores_tags(self):
        calls=[]
        def run(*args):
            calls.append(args)
            if len(calls)==2:raise RuntimeError('Tag failed')
        with self.assertRaisesRegex(RuntimeError,'Tag failed'):
            promote(run,['docker','compose'],{'core':'old-c','research':'old-r'},{'core':'new-c','research':'new-r'},lambda name:None)
        self.assertIn(('docker','image','tag','old-c','grevmind-core:rework'),calls)
        self.assertIn(('docker','image','tag','old-r','grevmind-research:local'),calls)
    def test_news_acceptance_requires_dates_readable_evidence_and_diversity(self):
        result={'ok':True,'coverage':{'publisher_count':2,'read_excerpt_count':2},'sources':[{'source_class':'newsroom_article','freshness':'within_requested_window','date_basis':'page_metadata','geographic_scope':'GB','page_read':True}]}
        item={'case':'news','status':'complete','reply':'Coverage: 2 publishers','calls':[{'tool':'web_search','arguments':{'purpose':'news','region':'GB','news_scope':'headlines'},'result':result}]}
        validate_cases([item])
        for field,value in (('publisher_count',1),('read_excerpt_count',0)):
            prior=result['coverage'][field];result['coverage'][field]=value
            with self.assertRaises(RuntimeError):validate_cases([item])
            result['coverage'][field]=prior
        result['sources'][0]['date_basis']='unknown'
        with self.assertRaises(RuntimeError):validate_cases([item])
    def test_text_coverage_exposes_single_publisher_and_unknown_dates(self):
        footer=source_links({'sources':[{'url':'https://www.bbc.co.uk/news/articles/x'}],'coverage':{'purpose':'news','publisher_count':1,'read_excerpt_count':0,'undated_count':1}})
        self.assertIn('Limited to one publisher',footer);self.assertIn('Publication date unavailable',footer)
        self.assertIn('readable excerpts from 0',footer)
    def test_uk_gate_rejects_the_previous_australian_scope_failure(self):
        source={'url':'https://www.theguardian.com/australia-news/live/2026/oct/28/example','source_class':'newsroom_article','freshness':'within_requested_window','date_basis':'page_metadata','geographic_scope':'other','page_read':True}
        item={'case':'news','status':'complete','reply':'Coverage: 3 publishers','calls':[{'tool':'web_search','arguments':{'purpose':'news','region':'GB','news_scope':'headlines'},'result':{'ok':True,'coverage':{'publisher_count':3,'read_excerpt_count':2},'sources':[source]}}]}
        with self.assertRaisesRegex(RuntimeError,'UK-section'):validate_cases([item])
    def test_each_news_link_has_its_own_evidence_and_date_label(self):
        result={'coverage':{'purpose':'news'},'sources':[{'url':'https://www.bbc.co.uk/news/articles/x','page_read':True,'freshness':'within_requested_window'},{'url':'https://news.sky.com/story/x','page_read':False,'freshness':'unknown'}]}
        footer=source_links(result)
        self.assertIn('(readable excerpt; dated in requested window)',footer)
        self.assertIn('(snippet only; date unconfirmed)',footer)
    def test_news_links_expose_the_actual_bulletin_date_and_search_only_dates(self):
        footer=source_links({'coverage':{'purpose':'news'},'sources':[{'url':'https://news.sky.com/story/a','freshness':'within_requested_window','date_basis':'search_metadata','published_at':'2026-10-27T17:04:23+00:00'}]})
        self.assertIn('as of 2026-10-27',footer);self.assertIn('search date only',footer)

if __name__=='__main__':unittest.main()
