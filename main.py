import os
import re
import json
import random
import datetime
import sys
import shutil
import matplotlib.pyplot as plt
from datetime import timedelta

# 开启 Windows CMD ANSI 颜色支持
os.system('')

# --- 1. 路径与配置 ---
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
JSON_DIR = os.path.join(BASE_DIR, "json")
LOG_DIR  = os.path.join(BASE_DIR, "log")

for folder in [DATA_DIR, JSON_DIR, LOG_DIR]:
    if not os.path.exists(folder): os.makedirs(folder)

DATA_FILE     = os.path.join(DATA_DIR, "questions.txt")
PROGRESS_FILE = os.path.join(JSON_DIR, "last_progress.json")
WRONG_DB      = os.path.join(JSON_DIR, "wrong_pool.json")

CLR_RESET   = "\033[0m"
CLR_TITLE   = "\033[1;36m" 
CLR_QUES    = "\033[1;33m" 
CLR_CORRECT = "\033[1;32m" 
CLR_ERROR   = "\033[1;31m" 
CLR_OPT     = "\033[0;37m" 
CLR_INFO    = "\033[1;35m" 

# --- 2. 自动化日志整理 ---
def archive_old_logs():
    if not os.path.exists(LOG_DIR): return
    today_str = datetime.date.today().strftime("%Y-%m-%d")
    folders = [f for f in os.listdir(LOG_DIR) if os.path.isdir(os.path.join(LOG_DIR, f)) 
               and re.match(r"\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}", f)]
    to_archive = {}
    for f in folders:
        date_part = f.split('_')[0]
        if date_part < today_str:
            if date_part not in to_archive: to_archive[date_part] = []
            to_archive[date_part].append(f)
    if not to_archive: return
    print(f"\n{CLR_INFO}🧹 正在自动整理昨日旧日志...{CLR_RESET}")
    for date_str, sub_folders in to_archive.items():
        daily_summary = {"date": date_str, "sessions": []}
        for sf in sorted(sub_folders):
            file_path = os.path.join(LOG_DIR, sf, "result.json")
            if os.path.exists(file_path):
                with open(file_path, "r", encoding="utf-8") as j:
                    data = json.load(j); data["time_detail"] = sf.split('_')[1].replace("-", ":")
                    daily_summary["sessions"].append(data)
        with open(os.path.join(LOG_DIR, f"Daily_Summary_{date_str}.json"), "w", encoding="utf-8") as f:
            json.dump(daily_summary, f, ensure_ascii=False, indent=4)
        for sf in sub_folders: shutil.rmtree(os.path.join(LOG_DIR, sf))
    print(f"{CLR_CORRECT}✅ 日志归档完成。{CLR_RESET}")

# --- 3. 错题库管理 ---
def get_wrong_dict():
    if os.path.exists(WRONG_DB):
        try:
            with open(WRONG_DB, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, dict) else {str(qid): 0 for qid in data}
        except: return {}
    return {}

def update_wrong_status(q_id, is_correct):
    wrong_data = get_wrong_dict()
    q_id_str = str(q_id)
    if is_correct:
        if q_id_str in wrong_data:
            wrong_data[q_id_str] += 1
            if wrong_data[q_id_str] >= 5:
                print(f"{CLR_CORRECT}🎉 该题已累计答对 5 次，已从错题库移除！{CLR_RESET}")
                del wrong_data[q_id_str]
            else: print(f"{CLR_INFO}💡 攻克进度: {wrong_data[q_id_str]}/5{CLR_RESET}")
    else:
        wrong_data[q_id_str] = 0
        print(f"{CLR_ERROR}❌ 答错了，该题攻克进度已重置。{CLR_RESET}")
    with open(WRONG_DB, "w", encoding="utf-8") as f:
        json.dump(wrong_data, f, ensure_ascii=False, indent=4)

# --- 4. 数据解析 ---
def load_questions():
    questions = []
    if not os.path.exists(DATA_FILE): return questions
    content = ""
    for enc in ['utf-8', 'gbk', 'utf-16']:
        try:
            with open(DATA_FILE, "r", encoding=enc) as f: content = f.read(); break
        except: continue
    
    header_re = re.compile(r"\[\s*(\d+)\s*\]\[\s*(.*?)\s*\]\[.*?\]\[.*?\]\[.*?\]\[\s*([A-Z|Y|N|√|×]+)\s*\]")
    matches = list(header_re.finditer(content))
    for idx, m in enumerate(matches):
        q_id, q_type, q_ans = m.group(1), m.group(2), m.group(3).upper().replace(" ", "").replace("√","Y").replace("×","N")
        raw_body = content[m.end() : (matches[idx+1].start() if idx+1 < len(matches) else len(content))].strip()
        lines = [l.strip() for l in raw_body.split('\n') if l.strip()]
        q_text, q_opts = [], []
        for l in lines:
            if re.match(r"^[A-F][\.、\s\)]", l): q_opts.append(l)
            else: q_text.append(l)
        questions.append({"id": q_id, "type": q_type, "answer": q_ans, "content": " ".join(q_text), "options": q_opts})
    return questions

# --- 5. 选项随机化辅助逻辑 ---
def get_randomized_options(q):
    if not q['options'] or "选择" not in q['type']:
        return q['options'], q['answer'], False
    
    is_multiple = len(q['answer']) > 1
    correct_contents = []
    for char in q['answer']:
        for o in q['options']:
            if o.strip().startswith(char):
                correct_contents.append(re.sub(r'^[A-F][\.、\s\)]', '', o).strip())
    
    all_contents = [re.sub(r'^[A-F][\.、\s\)]', '', o).strip() for o in q['options']]
    random.shuffle(all_contents)
    
    new_disp_opts = []
    new_ans_chars = []
    for idx, c in enumerate(all_contents):
        char = chr(65 + idx)
        new_disp_opts.append(f"{char}. {c}")
        if c in correct_contents:
            new_ans_chars.append(char)
            
    return new_disp_opts, "".join(sorted(new_ans_chars)), is_multiple

# --- 6. 答题引擎 ---
def start_quiz(qs_to_run, mode="sequence"):
    if not qs_to_run: return
    correct, answered = 0, 0
    total = len(qs_to_run)
    
    try:
        for i, q in enumerate(qs_to_run):
            disp_opts, target_ans, is_multiple = get_randomized_options(q)

            print(f"\n{CLR_TITLE}{'='*60}{CLR_RESET}\n{CLR_INFO}[{i+1}/{total}] {q['type']} ID:{q['id']}{CLR_RESET}")
            print(f"{CLR_QUES}题目：{q['content']}{CLR_RESET}")
            for o in disp_opts: print(f"{CLR_OPT}  {o}{CLR_RESET}")
            
            while True:
                raw_in = input(f"\n{CLR_TITLE}👉 您的答案 (Q退出/数字映射): {CLR_RESET}").strip().upper()
                
                if raw_in in ['Q', 'QUIT', 'EXIT', '退出']: return
                if not raw_in:
                    print(f"{CLR_ERROR}⚠️ 输入不能为空！{CLR_RESET}"); continue

                # --- 数字 1234 转换为 ABCD 逻辑 ---
                u_in = ""
                for char in raw_in:
                    if char.isdigit():
                        num = int(char)
                        if 1 <= num <= 6:
                            u_in += chr(64 + num) # 1->A, 2->B...
                        else:
                            u_in += char # 保持原样待后续校验拦截
                    else:
                        u_in += char

                # 合法性检查
                valid_chars = [chr(65 + j) for j in range(len(disp_opts))]
                is_judge = "判断" in q['type']
                if is_judge: valid_chars.extend(['Y', 'N', '√', '×'])

                if any(char not in valid_chars for char in u_in):
                    valid_nums = [str(j+1) for j in range(len(disp_opts))]
                    print(f"{CLR_ERROR}⚠️ 非法输入！本题可用: {valid_chars} 或数字 {valid_nums}{CLR_RESET}"); continue

                if is_judge:
                    if len(u_in) > 1: print(f"{CLR_ERROR}⚠️ 判断题只能输入1个字符！{CLR_RESET}"); continue
                elif is_multiple:
                    if len(u_in) < 2: print(f"{CLR_ERROR}⚠️ 多选题至少选择2个选项！{CLR_RESET}"); continue
                else:
                    if len(u_in) > 1: print(f"{CLR_ERROR}⚠️ 单选题只能输入1个选项！{CLR_RESET}"); continue
                
                break

            final_user = "".join(sorted(u_in)).replace("√","Y").replace("×","N")
            final_target = "".join(sorted(target_ans)).replace("√","Y").replace("×","N")

            if final_user == final_target:
                print(f"{CLR_CORRECT}√ 正确！{CLR_RESET}"); correct += 1
                update_wrong_status(q['id'], True)
            else:
                print(f"{CLR_ERROR}× 错误！正确答案是：{target_ans}{CLR_RESET}")
                update_wrong_status(q['id'], False)
            
            answered += 1
            if mode == "sequence":
                with open(PROGRESS_FILE, "w") as f:
                    json.dump({"last_index": i + 1, "date": str(datetime.date.today())}, f)

    except (KeyboardInterrupt, EOFError): 
        pass
    finally:
        if answered > 0:
            now_str = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
            session_dir = os.path.join(LOG_DIR, now_str)
            os.makedirs(session_dir)
            with open(os.path.join(session_dir, "result.json"), "w", encoding="utf-8") as f:
                json.dump({"mode": mode, "answered": answered, "correct": correct, "total": total}, f)
        print(f"\n{CLR_INFO}练习中止。共答 {answered} 题，正确率: {(correct/answered*100 if answered>0 else 0):.1f}%{CLR_RESET}")

# --- 7. 退出回顾 ---
def exit_review(all_qs):
    if not all_qs: return
    w_dict = get_wrong_dict()
    print(f"\n{CLR_TITLE}{'─'*60}{CLR_RESET}")
    if w_dict:
        t_id = random.choice(list(w_dict.keys()))
        t = next((q for q in all_qs if q['id'] == t_id), None)
        if t:
            print(f"{CLR_INFO}💡 临别记忆 (错题回顾): {CLR_RESET}")
            print(f"{CLR_QUES}{t['type']} ID:{t['id']} - {t['content']}{CLR_RESET}")
            disp_opts, target_ans, _ = get_randomized_options(t)
            for o in disp_opts: print(f"{CLR_OPT}  {o}{CLR_RESET}")
            print(f"\n{CLR_CORRECT}✅ 正确答案：{target_ans}  (攻克进度: {w_dict[t_id]}/5){CLR_RESET}")
    print(f"{CLR_TITLE}🚀 祝您顺利通过考试！再见！\n{'─'*60}{CLR_RESET}")

# --- 8. 主循环 ---
def main():
    archive_old_logs()
    all_qs = load_questions()
    if not all_qs: 
        print(f"{CLR_ERROR}未找到题目文件！{CLR_RESET}"); return
    
    exit_commands = ['6', 'Q', 'QUIT', 'EXIT', '退出']
    
    try:
        while True:
            w_dict = get_wrong_dict()
            print(f"\n{CLR_TITLE}╔══════════════════════════════════════════╗")
            print(f"║      🚀  理论答题系统2.2.1               ║")
            print(f"╚══════════════════════════════════════════╝{CLR_RESET}")
            print(f"  当前错题库剩余: {CLR_ERROR}{len(w_dict)}{CLR_RESET} 题")
            print("  1. 顺序模式    2. 随机100题   3. 继续上次进度")
            print("  4. 错题攻克    5. 趋势分析    6. 退出系统")
            print("  7. 跳转题号    8. 区间顺序练习 9. 区间乱序随机")
            
            c = input(f"\n{CLR_INFO}请选择: {CLR_RESET}").strip().upper()
            
            if c in exit_commands: break
            
            if c == '1': start_quiz(all_qs, "sequence")
            elif c == '2': 
                num = min(len(all_qs), 100)
                start_quiz(random.sample(all_qs, num), "random_100")
            elif c == '3':
                if os.path.exists(PROGRESS_FILE):
                    with open(PROGRESS_FILE, "r") as f: p = json.load(f)
                    start_quiz(all_qs[p.get('last_index', 0):], "resume")
                else: print("暂无存档。")
            elif c == '4':
                w_qs = [q for q in all_qs if q['id'] in w_dict]
                if w_qs: start_quiz(w_qs, "wrong_review")
                else: print(f"{CLR_CORRECT}错题库已清空！{CLR_RESET}")
            elif c == '5': show_accuracy()
            elif c == '7':
                tid = input(f"{CLR_QUES}起始 ID: {CLR_RESET}").strip()
                idx = next((i for i, q in enumerate(all_qs) if q['id'] == tid), None)
                if idx is not None: start_quiz(all_qs[idx:], "jump")
                else: print(f"{CLR_ERROR}未找到 ID！{CLR_RESET}")
            elif c == '8' or c == '9':
                sid = input(f"{CLR_QUES}区间开始 ID: {CLR_RESET}").strip()
                eid = input(f"{CLR_QUES}区间结束 ID: {CLR_RESET}").strip()
                idx_s = next((i for i, q in enumerate(all_qs) if q['id'] == sid), None)
                idx_e = next((i for i, q in enumerate(all_qs) if q['id'] == eid), None)
                if idx_s is not None and idx_e is not None:
                    if idx_s > idx_e: idx_s, idx_e = idx_e, idx_s
                    range_qs = all_qs[idx_s : idx_e + 1]
                    if c == '9': random.shuffle(range_qs)
                    start_quiz(range_qs, "range_seq" if c == '8' else "range_rand")
                else: print(f"{CLR_ERROR}ID 输入有误！{CLR_RESET}")
    except Exception as e:
        print(f"错误: {e}")
    finally:
        exit_review(all_qs)

def show_accuracy():
    if not os.path.exists(LOG_DIR): return
    plt.rcParams['font.sans-serif']=['SimHei']; plt.figure(figsize=(10,5))
    dates = [(datetime.date.today() - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(6, -1, -1)]
    y = []
    for d in dates:
        rates = []
        for f in [f for f in os.listdir(LOG_DIR) if f.startswith(d) and os.path.isdir(os.path.join(LOG_DIR, f))]:
            p = os.path.join(LOG_DIR, f, "result.json")
            if os.path.exists(p):
                with open(p, "r") as j:
                    rd = json.load(j); rates.append(rd['correct']/rd['answered']) if rd['answered']>0 else None
        arc = os.path.join(LOG_DIR, f"Daily_Summary_{d}.json")
        if os.path.exists(arc):
            with open(arc, "r", encoding="utf-8") as j:
                ad = json.load(j)
                for s in ad['sessions']: rates.append(s['correct']/s['answered']) if s['answered']>0 else None
        y.append(sum(rates)/len(rates)*100 if rates else 0)
    plt.plot(dates, y, marker='o', color='#00b894'); plt.title("近七天正确率趋势 (%)"); plt.ylim(0,105); plt.grid(True); plt.show()

if __name__ == "__main__":
    main()