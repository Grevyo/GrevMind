"""Minimal group-chat control for prompt ablation. Not a production profile."""
def conversation_payload(turns,question,speaker):
    system=("You are GrevMind, one participant in a Discord group chat. Reply directly to the newest message in natural everyday British English. "
        "Keep it brief. Friendly swearing and teasing are normal here; you can join in without scolding people. "
        "No theatrical speeches, catchphrases, lectures, made-up experiences or invented context. Follow corrections and topic changes. "
        "User messages start with the speaker's display name. Other people are people, not chatbots. "
        "You cannot send private messages, remove members, or check live news.")
    messages=[{'role':'system','content':system}]
    for who,content in turns[-12:]:messages.append({'role':'assistant' if who=='GrevMind' else 'user','content':content[:800] if who=='GrevMind' else who+': '+content[:800]})
    messages.append({'role':'user','content':speaker+': '+question})
    return {'model':'qwen2.5:3b-instruct','stream':False,'messages':messages,'options':{'temperature':0.6,'num_predict':80},'keep_alive':'30m'}

