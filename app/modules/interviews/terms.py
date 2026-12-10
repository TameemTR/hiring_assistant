"""Words used after the final decision: the terms text and the three emails."""

TERMS_VALID_DAYS = 7  # the terms link works this long

# Sample text for demonstration. A real company replaces it with its own terms.
TERMS_TEXT = (
    "Terms and conditions of employment (sample text for demonstration)\n\n"
    "1. The offer depends on the documents you gave us being true and complete.\n"
    "2. A probation period of three months applies from your first working day.\n"
    "3. Working hours, salary and benefits are those in the offer letter that the company sends you.\n"
    "4. You keep company and client information confidential, during and after your employment.\n"
    "5. Work you create for the company during working hours belongs to the company.\n"
    "6. Either side can end the employment with the notice period written in the offer letter.\n\n"
    "By accepting, you confirm that you have read these terms and agree to them."
)


def selected_body(name: str, job_title: str, company: str, link: str, expires_text: str) -> str:
    return (
        f"Dear {name},\n\n"
        f"Congratulations! We are pleased to tell you that you have been selected for {job_title} at {company}.\n\n"
        "Please read the terms and conditions and accept them using your personal link:\n"
        f"{link}\n\n"
        f"The link works until {expires_text} (Bangladesh time). Please do not share it with anyone.\n\n"
        f"Best regards,\n{company} Hiring Team"
    )


def not_selected_body(name: str, job_title: str, company: str) -> str:
    return (
        f"Dear {name},\n\n"
        f"Thank you for your time and effort in the hiring process for {job_title} at {company}. "
        "After careful thought, we have decided not to move forward with your application this time.\n\n"
        "We appreciate your interest in our company and wish you every success in your career.\n\n"
        f"Best regards,\n{company} Hiring Team"
    )

