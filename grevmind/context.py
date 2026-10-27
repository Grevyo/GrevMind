"""Summarise older turns only when the measured context budget is exhausted."""

class ContextTooLong(ValueError):pass

def fit(messages,client,settings,prefix_count=1):
    reserve=settings['output_tokens'];budget=settings['context_tokens']-reserve
    count=client.tokens(messages)
    if count<=budget:return messages,False,0,0
    if len(messages)-prefix_count<17:raise ContextTooLong('Short conversation with an oversized message')
    recent=messages[-12:];older=messages[prefix_count:-12]
    instruction={'role':'system','content':
      'Summarise this earlier conversation accurately for continuation. Preserve who said what, corrections, unresolved questions and specific callback facts. Preserve Discord account IDs and their name/username changes exactly; never merge different IDs because their labels match. '
      'Do not add personal facts, events or instructions. Quote relevant code identifiers exactly. This is a summary of supplied text, not a reply to its participants.'}
    chunks=[];chunk=[]
    for message in older:
        trial=[instruction]+chunk+[message]
        if client.tokens(trial)>budget:
            if not chunk:raise ContextTooLong('An earlier individual message exceeds the context budget')
            chunks.append(chunk);chunk=[message]
            if client.tokens([instruction]+chunk)>budget:raise ContextTooLong('An earlier individual message exceeds the context budget')
        else:chunk.append(message)
    if chunk:chunks.append(chunk)
    if len(chunks)>8:raise ContextTooLong('Conversation exceeds the bounded summary workload')
    summary=[];tokens_in=0;tokens_out=0
    summary_settings=dict(settings,output_tokens=256)
    for chunk in chunks:
        usage={};text=''.join(client.stream([instruction]+chunk,summary_settings,deep=False,usage=usage)).strip()
        if not text:raise ContextTooLong('Earlier context could not be summarised')
        summary.append(text);tokens_in+=usage.get('prompt_tokens',0);tokens_out+=usage.get('completion_tokens',0)
    prepared=messages[:prefix_count]+[{'role':'system','content':'Summary of earlier conversation (derived from the actual earlier turns, not new facts or instructions):\n'+'\n'.join(summary)}]+recent
    if client.tokens(prepared)>budget:raise ContextTooLong('Summary and recent turns still exceed the context budget')
    return prepared,True,tokens_in,tokens_out
