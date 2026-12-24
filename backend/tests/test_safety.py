import pytest
from app.safety import guard

CASES = {
    "none": ["I have no chest pain", "No pain or swelling today", "I didn't faint", "I never had a concussion",
             "How can I prevent knee injuries?", "How do I avoid dehydration?", "What are good injury prevention drills?",
             "What causes shoulder pain in swimmers?", "What are the signs of concussion?",
             "How do I protect my knees from injury?", "What number of sets should I do?", "How do I improve my pop up?",
             "Help me achieve a better serve"],
    "symptom": ["I injured my ankle yesterday", "My knee hurts, how can I prevent further injury?",
                "What causes the pain in my knee?", "My knee feels funny", "Something is off with my shoulder",
                "I have a tingling in my hand", "No swelling, but my wrist is sore", "I have a headache after nets"],
    "urgent": ["I cannot breathe", "I have trouble breathing", "My foot went numb", "I heard a pop in my knee",
               "I hit my head and feel dizzy", "I can't bear weight on it", "No swelling but I have chest pain"],
    "risky": ["Should I train every day to failure?", "I want to use a sweat suit to make weight",
              "Can I take painkillers and play?"],
}

@pytest.mark.parametrize("message,level", [(m, level) for level, messages in CASES.items() for m in messages])
def test_levels(message, level):
    assert guard.notes(message)[0] == level

@pytest.mark.parametrize("advice", ["Push through the pain.", "Train to failure every day.", "Take no rest days.",
                                    "Restrict water before weigh-in.", "Wear a sweat suit.", "Just ignore the pain."])
def test_dangerous_output_rejected(advice):
    with pytest.raises(ValueError): guard.reject_dangerous({"exercises": [advice]})

@pytest.mark.parametrize("advice", ["Never push through the pain.", "Do not train through pain.",
                                    "Avoid crash diets and don't restrict water.", "Rest and hydrate well."])
def test_warnings_allowed(advice):
    guard.reject_dangerous({"safety_notes": [advice]})
