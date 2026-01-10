"""
Tutor Mode Fine-tuning and Chain-of-Thought Exploration
Future enhancements for AttendingAI Tutor Mode
"""

from pathlib import Path
import json
from datetime import datetime
from typing import List, Dict, Any, Optional

class TutorModeAnalytics:
    """
    Analytics and data collection for Tutor Mode fine-tuning
    """
    
    def __init__(self):
        self.data_file = Path(__file__).parent / "tutor_mode_data.json"
        self.conversations = []
    
    def log_conversation(self, 
                        card_id: int,
                        deck_id: int,
                        assessment_result: Dict[str, Any],
                        user_answer: str,
                        question: str,
                        official_answer: str,
                        conversation_history: List[Dict[str, str]],
                        final_question: str,
                        tutor_response: str,
                        user_satisfaction: Optional[int] = None):
        """
        Log a complete tutor conversation for analysis
        
        Args:
            card_id: Anki card ID
            deck_id: Deck ID
            assessment_result: The assessment result that triggered tutor mode
            user_answer: User's original answer
            question: Card question
            official_answer: Card official answer
            conversation_history: List of {user: str, tutor: str} exchanges
            final_question: The last question asked
            tutor_response: The final tutor response
            user_satisfaction: Optional 1-5 rating of tutor helpfulness
        """
        conversation_data = {
            "timestamp": datetime.now().isoformat(),
            "card_id": card_id,
            "deck_id": deck_id,
            "assessment_score": assessment_result.get("score", 0),
            "assessment_percent": assessment_result.get("percent", 0),
            "assessment_verdict": assessment_result.get("verdict", ""),
            "omissions": assessment_result.get("omissions", []),
            "corrections": assessment_result.get("corrections", []),
            "teaching_points": assessment_result.get("teaching_points", []),
            "user_answer": user_answer,
            "question": question,
            "official_answer": official_answer,
            "conversation_history": conversation_history,
            "final_question": final_question,
            "tutor_response": tutor_response,
            "user_satisfaction": user_satisfaction,
            "conversation_length": len(conversation_history),
            "question_types": self._categorize_questions(conversation_history + [{"user": final_question, "tutor": tutor_response}])
        }
        
        self.conversations.append(conversation_data)
        self._save_data()
    
    def _categorize_questions(self, conversation: List[Dict[str, str]]) -> List[str]:
        """Categorize the types of questions asked"""
        categories = []
        
        for exchange in conversation:
            question = exchange.get("user", "").lower()
            
            if any(word in question for word in ["why", "reasoning", "explain", "grade"]):
                categories.append("grade_explanation")
            elif any(word in question for word in ["elaborate", "more", "detail", "clarify"]):
                categories.append("concept_elaboration")
            elif any(word in question for word in ["improve", "better", "study", "focus"]):
                categories.append("improvement_advice")
            elif any(word in question for word in ["correct", "answer", "official"]):
                categories.append("answer_clarification")
            elif any(word in question for word in ["don't understand", "confused", "unclear"]):
                categories.append("confusion_resolution")
            else:
                categories.append("general_inquiry")
        
        return list(set(categories))  # Remove duplicates
    
    def _save_data(self):
        """Save conversation data to file"""
        try:
            with open(self.data_file, 'w') as f:
                json.dump(self.conversations, f, indent=2)
        except Exception as e:
            print(f"[TutorMode] Error saving analytics data: {e}")
    
    def load_data(self) -> List[Dict[str, Any]]:
        """Load conversation data from file"""
        try:
            if self.data_file.exists():
                with open(self.data_file, 'r') as f:
                    return json.load(f)
        except Exception as e:
            print(f"[TutorMode] Error loading analytics data: {e}")
        return []
    
    def get_analytics_summary(self) -> Dict[str, Any]:
        """Get analytics summary for fine-tuning insights"""
        data = self.load_data()
        
        if not data:
            return {"total_conversations": 0, "message": "No tutor conversations recorded yet"}
        
        # Basic stats
        total_conversations = len(data)
        total_exchanges = sum(conv["conversation_length"] for conv in data)
        avg_conversation_length = total_exchanges / total_conversations if total_conversations > 0 else 0
        
        # Question type analysis
        all_question_types = []
        for conv in data:
            all_question_types.extend(conv.get("question_types", []))
        
        question_type_counts = {}
        for q_type in all_question_types:
            question_type_counts[q_type] = question_type_counts.get(q_type, 0) + 1
        
        # Score distribution analysis
        score_distribution = {}
        for conv in data:
            score = conv.get("assessment_score", 0)
            score_distribution[score] = score_distribution.get(score, 0) + 1
        
        # Satisfaction analysis (if available)
        satisfaction_scores = [conv.get("user_satisfaction") for conv in data if conv.get("user_satisfaction")]
        avg_satisfaction = sum(satisfaction_scores) / len(satisfaction_scores) if satisfaction_scores else None
        
        return {
            "total_conversations": total_conversations,
            "total_exchanges": total_exchanges,
            "avg_conversation_length": round(avg_conversation_length, 2),
            "question_type_distribution": question_type_counts,
            "score_distribution": score_distribution,
            "avg_user_satisfaction": round(avg_satisfaction, 2) if avg_satisfaction else None,
            "satisfaction_responses": len(satisfaction_scores)
        }


class ChainOfThoughtEnhancer:
    """
    Enhance tutor responses with chain-of-thought reasoning
    """
    
    @staticmethod
    def build_cot_prompt(base_prompt: str, question: str, context: Dict[str, Any]) -> str:
        """
        Build a chain-of-thought enhanced prompt for tutor responses
        
        Args:
            base_prompt: The base tutor prompt
            question: User's question
            context: Assessment context and conversation history
            
        Returns:
            Enhanced prompt with chain-of-thought instructions
        """
        
        cot_instructions = """
CHAIN-OF-THOUGHT REASONING:
When responding to the student's question, follow this reasoning process:

1. **Understanding**: First, clearly understand what the student is asking
2. **Context Analysis**: Consider the assessment results and what they reveal about the student's knowledge
3. **Knowledge Gap Identification**: Identify specific gaps or misconceptions
4. **Explanation Strategy**: Determine the best way to explain (examples, analogies, step-by-step)
5. **Response Construction**: Build a clear, educational response
6. **Verification**: Ensure the response addresses the student's specific question

Your response should show this reasoning process implicitly through:
- Clear structure and logical flow
- Specific examples that relate to the student's answer
- Step-by-step explanations for complex concepts
- Analogies or comparisons when helpful
- Direct connection to the assessment feedback

Remember: The student is asking because they want to understand, not just get an answer.
        """
        
        return f"{base_prompt}\n\n{cot_instructions}"
    
    @staticmethod
    def enhance_response_with_examples(response: str, 
                                     user_answer: str, 
                                     official_answer: str,
                                     omissions: List[str],
                                     corrections: List[str]) -> str:
        """
        Enhance a tutor response with specific examples from the assessment
        
        Args:
            response: The base tutor response
            user_answer: Student's original answer
            official_answer: Official card answer
            omissions: Missing concepts from assessment
            corrections: Incorrect statements from assessment
            
        Returns:
            Enhanced response with specific examples
        """
        
        enhanced_parts = [response]
        
        # Add specific examples if relevant
        if omissions:
            enhanced_parts.append(f"\n**Specific to your answer:** You mentioned concepts like '{user_answer[:50]}...' but missed some key points like {omissions[0]}.")
        
        if corrections:
            enhanced_parts.append(f"\n**Correction needed:** In your answer, you stated something that needs adjustment: {corrections[0]}")
        
        # Add comparison if helpful
        if len(official_answer) > 50:
            enhanced_parts.append(f"\n**The complete answer includes:** {official_answer[:100]}...")
        
        return "\n".join(enhanced_parts)


class FineTuningDataCollector:
    """
    Collect data for potential LLM fine-tuning
    """
    
    def __init__(self):
        self.analytics = TutorModeAnalytics()
    
    def prepare_fine_tuning_dataset(self) -> List[Dict[str, str]]:
        """
        Prepare conversation data in format suitable for fine-tuning
        
        Returns:
            List of training examples in format:
            [{"prompt": str, "completion": str, "metadata": dict}]
        """
        conversations = self.analytics.load_data()
        training_examples = []
        
        for conv in conversations:
            # Create training examples from each exchange
            for i, exchange in enumerate(conv["conversation_history"]):
                # Build the prompt context
                context_prompt = self._build_context_prompt(conv, exchange["user"], i)
                
                training_example = {
                    "prompt": context_prompt,
                    "completion": exchange["tutor"],
                    "metadata": {
                        "card_id": conv["card_id"],
                        "deck_id": conv["deck_id"],
                        "assessment_score": conv["assessment_score"],
                        "question_type": conv["question_types"][i] if i < len(conv["question_types"]) else "general",
                        "conversation_position": i,
                        "user_satisfaction": conv.get("user_satisfaction")
                    }
                }
                
                training_examples.append(training_example)
        
        return training_examples
    
    def _build_context_prompt(self, conv: Dict[str, Any], current_question: str, position: int) -> str:
        """Build context prompt for fine-tuning"""
        
        # Assessment context
        context_parts = [
            f"ASSESSMENT CONTEXT:",
            f"Question: {conv['question'][:200]}...",
            f"Student Answer: {conv['user_answer'][:200]}...",
            f"Official Answer: {conv['official_answer'][:200]}...",
            f"Score: {conv['assessment_score']}/5 ({conv['assessment_percent']}%)",
            f"Verdict: {conv['assessment_verdict']}",
        ]
        
        if conv.get("omissions"):
            context_parts.append(f"Omissions: {', '.join(conv['omissions'][:2])}")
        
        if conv.get("corrections"):
            context_parts.append(f"Corrections: {', '.join(conv['corrections'][:2])}")
        
        # Conversation history
        if position > 0:
            context_parts.append("\nCONVERSATION HISTORY:")
            for i, exchange in enumerate(conv["conversation_history"][:position]):
                context_parts.append(f"{i+1}. Student: {exchange['user'][:100]}...")
                context_parts.append(f"   Tutor: {exchange['tutor'][:100]}...")
        
        context_parts.append(f"\nCURRENT QUESTION: {current_question}")
        
        return "\n".join(context_parts)
    
    def export_for_fine_tuning(self, output_file: str = "tutor_mode_training_data.json"):
        """Export training data for fine-tuning"""
        training_data = self.prepare_fine_tuning_dataset()
        
        output_path = Path(__file__).parent / output_file
        
        try:
            with open(output_path, 'w') as f:
                json.dump(training_data, f, indent=2)
            
            print(f"[TutorMode] Exported {len(training_data)} training examples to {output_path}")
            return True
        except Exception as e:
            print(f"[TutorMode] Error exporting training data: {e}")
            return False


# Future integration points for fine-tuning
def integrate_tutor_analytics():
    """
    Integration function to add analytics to tutor mode
    Call this from tutor_mode.py when conversation ends
    """
    analytics = TutorModeAnalytics()
    return analytics

def enhance_tutor_prompt_with_cot(base_prompt: str, question: str, context: Dict[str, Any]) -> str:
    """
    Integration function to enhance tutor prompts with chain-of-thought
    """
    return ChainOfThoughtEnhancer.build_cot_prompt(base_prompt, question, context)

def collect_fine_tuning_data():
    """
    Integration function to collect data for fine-tuning
    """
    collector = FineTuningDataCollector()
    return collector.export_for_fine_tuning()

# Example usage and future implementation notes:
"""
FUTURE IMPLEMENTATION ROADMAP:

1. **Immediate Integration (Next Update)**:
   - Add analytics logging to TutorModeDialog
   - Integrate chain-of-thought prompt enhancement
   - Add user satisfaction rating to tutor dialog

2. **Medium-term Enhancements**:
   - Implement conversation quality scoring
   - Add adaptive prompting based on student performance
   - Create tutor response templates for common question types

3. **Advanced Features**:
   - Fine-tune a specialized tutor model on collected data
   - Implement conversation memory across sessions
   - Add personalized learning path recommendations

4. **Integration Points**:
   - Modify tutor_mode.py to use analytics logging
   - Add satisfaction rating UI to tutor dialog
   - Create admin interface for viewing analytics
   - Export functionality for fine-tuning data

USAGE EXAMPLE:
```python
# In tutor_mode.py, after each tutor response:
analytics = integrate_tutor_analytics()
analytics.log_conversation(
    card_id=card.id,
    deck_id=card.did,
    assessment_result=assessment_result,
    user_answer=user_answer,
    question=question,
    official_answer=official_answer,
    conversation_history=self.conversation_history,
    final_question=question_text,
    tutor_response=ai_response,
    user_satisfaction=user_rating  # From UI rating widget
)

# Enhanced prompting:
enhanced_prompt = enhance_tutor_prompt_with_cot(base_prompt, question_text, context)
```
"""
