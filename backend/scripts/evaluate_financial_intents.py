"""Run from backend: python -m scripts.evaluate_financial_intents"""
import json
from sklearn.metrics import classification_report, confusion_matrix, accuracy_score
from app.services.financial_intent_classifier import rows, model, predict

def evaluate():
    test = [r for r in rows() if r['split']=='test']
    x = [r['text'] for r in test]; y = [r['intent'] for r in test]
    m = model(); pred = m.predict(x); labels = list(m.classes_)
    accepted = [(a,predict(q)) for a,q in zip(y,x)]
    selected = [(a,p) for a,p in accepted if p['accepted']]
    return {'test_count':len(y), 'accuracy':accuracy_score(y,pred), 'report':classification_report(y,pred,labels=labels,output_dict=True,zero_division=0), 'labels':labels,'confusion_matrix':confusion_matrix(y,pred,labels=labels).tolist(), 'accepted_count':len(selected),'accepted_accuracy':sum(a==p['intent'] for a,p in selected)/len(selected) if selected else None}
if __name__=='__main__': print(json.dumps(evaluate(),indent=2))
