# Delhi High Court Case Fetcher & Mini-Dashboard

## Court Chosen
Delhi High Court (delhihighcourt.nic.in)

## Setup

1. Clone repo
2. Create and activate Python virtualenv
3. `pip install -r requirements.txt`
4. Install Tesseract OCR: 
   - Windows: Download and install from https://github.com/UB-Mannheim/tesseract/wiki
   - Linux: `sudo apt install tesseract-ocr`
   - Mac: `brew install tesseract`
5. Run app: `python app.py`
6. Open `http://127.0.0.1:5000` in browser

## CAPTCHA Strategy
The application uses automated CAPTCHA solving:
1. Selenium captures a screenshot of the CAPTCHA element
2. OpenCV processes the image (grayscale, thresholding, morphology)
3. Tesseract OCR extracts the text from the processed image
4. The extracted text is submitted automatically

## Environment variables
- Flask app secret key set directly in `app.py` (replace with environment variable in production)

## Usage
- Select case type, enter case number and filing year
- The application automatically handles CAPTCHA solving
- View case metadata and download latest order PDFs if available
- Error messages shown for invalid inputs or site issues

## Notes
- CAPTCHA solving accuracy may vary depending on image quality
- Parsing selectors might need adjustment if website structure changes
- Tested at time of submission

---
