"""Read declared page metadata only; it is evidence supplied by the publisher."""
import json
from html.parser import HTMLParser

class Metadata(HTMLParser):
    def __init__(self):super().__init__();self.result={};self.in_title=False;self.in_json=False;self.parts=[]
    def handle_starttag(self,tag,attributes):
        attributes=dict(attributes)
        if tag=='title':self.in_title=True
        if tag=='script' and attributes.get('type','').lower()=='application/ld+json':self.in_json=True;self.parts=[]
        if tag=='meta':
            key=(attributes.get('property') or attributes.get('name') or '').lower();value=attributes.get('content','')
            if key in ('article:published_time','datepublished','parsely-pub-date','dc.date.issued'):self.result.setdefault('page_published_at',value[:100])
            if key in ('og:image','og:image:secure_url','twitter:image','twitter:image:src') and value.strip():self.result.setdefault('page_image',value.strip()[:1500])
            if key in ('article:modified_time','og:updated_time','datemodified'):self.result.setdefault('page_updated_at',value[:100])
    def handle_data(self,value):
        if self.in_title:self.result['page_title']=(self.result.get('page_title','')+value)[:200]
        if self.in_json and sum(map(len,self.parts))<100000:self.parts.append(value)
    def handle_endtag(self,tag):
        if tag=='title':self.in_title=False
        if tag=='script' and self.in_json:
            self.in_json=False
            try:self.visit(json.loads(''.join(self.parts)))
            except (ValueError,RecursionError):pass
            self.parts=[]
    def visit(self,value,depth=0):
        if depth>8:return
        if isinstance(value,list):
            for item in value[:20]:self.visit(item,depth+1)
        elif isinstance(value,dict):
            types=value.get('@type',[]);types=[types] if isinstance(types,str) else types
            article_types=('NewsArticle','Article','LiveBlogPosting','ReportageNewsArticle','AnalysisNewsArticle','OpinionNewsArticle','BackgroundNewsArticle','ReviewNewsArticle','TechArticle')
            if isinstance(types,list) and any(item in article_types for item in types):
                self.result['reported_article_type']=next(item for item in types if item in article_types)
                for key,target in (('datePublished','page_published_at'),('dateModified','page_updated_at')):
                    if isinstance(value.get(key),str):self.result.setdefault(target,value[key][:100])
                if value.get('isAccessibleForFree') is False or value.get('isAccessibleForFree')=='false':self.result['access_restricted']=True
                if isinstance(value.get('articleSection'),str):self.result['reported_section']=value['articleSection'][:100]
            if '@graph' in value:self.visit(value['@graph'],depth+1)

def read_metadata(raw):
    parser=Metadata();parser.feed(raw.decode('utf8',errors='replace'));return parser.result
