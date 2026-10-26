"""Normal/deep only. No tool, memory, code-specialist or cloud routes."""
import re

def choose(messages,forced=None,long_chars=24000):
    if forced:return forced,'Explicit /'+forced+' override'
    text=messages[-1]['content']
    if sum(len(m['content']) for m in messages)>long_chars:return 'deep','Long conversation or document'
    if re.search(r'\b(?:think deeply|deep reasoning|in depth|in-depth|rigorous analysis|prove rigorously)\b',text,re.I):
        return 'deep','Explicit request for deeper reasoning'
    return 'fast','Normal conversation'
