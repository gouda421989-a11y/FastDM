# FastDM

## التشغيل
1. ثبّت Python 3.10+ ثم:  `pip install -r requirements.txt`
2. شغّل:  `python main.py`
3. (اختياري لكن مهم للفيديوهات) ثبّت ffmpeg عشان دمج الصوت والصورة وMP3.

## إضافة كروم / إيدج / براف
1. افتح `chrome://extensions` وفعّل Developer mode
2. Load unpacked ← اختار فولدر `extension`
3. سيب البرنامج شغال: أي تحميل في المتصفح هيتحول له تلقائياً،
   وكليك يمين على أي لينك/فيديو/صفحة ← Download with FastDM
   وكمان زرار أزرق بيظهر فوق أي فيديو لما تحرك الماوس عليه (لازم تعمل Reload للإضافة بعد التحديث)

## تحويله لبرنامج يتسطب
شغّل `build_windows.bat` ← بيطلع `dist\FastDM.exe`.
وبعدها ممكن تعمل Installer بـ Inno Setup (مجاني).

## لو يوتيوب وقف
حدّث الأداة: `pip install -U yt-dlp` (وممكن تحتاج JavaScript runtime زي Deno حسب تحديثات يوتيوب).

## الخطوة الجاية (v1.2)
- البرنامج بيقعد في الـ System Tray لما تقفل الشباك (كليك يمين على الأيقونة: Show / Quit).
- علامة "Shut down PC when all downloads finish" فوق: بتطفي الجهاز بعد آخر تحميل (مع 60 ثانية تلغي فيها).
- `FastDM.exe --minimized` بيشتغل مخفي في التراي.

## طريقة الحصول على الـ .exe (اختار واحدة)
1) على ويندوز: شغّل `build_windows.bat` ← `dist\FastDM.exe`، وبعدها افتح `installer.iss` بـ Inno Setup واضغط Compile ← `installer\FastDM-Setup.exe`.
2) من غير ما تثبت حاجة: ارفع الفولدر على GitHub (repo خاص مجاني) وروح Actions ← Build FastDM for Windows ← Run workflow،
   وبعد دقايق نزّل الـ Artifact اللي فيه `FastDM-Setup.exe`.
