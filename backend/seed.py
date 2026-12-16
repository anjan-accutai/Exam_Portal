from datetime import datetime, timezone
from db import get_connection

SAMPLE_STUDENTS = [
    # Class 5 (10 students)
    ("STU108", "Sanya Reddy", "2015-02-25", "Class 5"),
    ("STU501", "Aryan Mehta", "2015-03-14", "Class 5"),
    ("STU502", "Ishita Joshi", "2015-05-19", "Class 5"),
    ("STU503", "Vivaan Rao", "2015-07-08", "Class 5"),
    ("STU504", "Kavya Menon", "2015-08-21", "Class 5"),
    ("STU505", "Reyansh Kapoor", "2015-10-03", "Class 5"),
    ("STU506", "Myra Das", "2015-11-17", "Class 5"),
    ("STU507", "Advait Kulkarni", "2015-12-09", "Class 5"),
    ("STU508", "Nisha Chatterjee", "2015-04-11", "Class 5"),
    ("STU509", "Devansh Malhotra", "2015-09-28", "Class 5"),
    # Class 6 (10 students)
    ("STU107", "Vihaan Gupta", "2014-07-12", "Class 6"),
    ("STU601", "Aadhya Verma", "2014-01-18", "Class 6"),
    ("STU602", "Krish Nair", "2014-02-22", "Class 6"),
    ("STU603", "Pari Bansal", "2014-03-30", "Class 6"),
    ("STU604", "Shaurya Tiwari", "2014-05-09", "Class 6"),
    ("STU605", "Tara Bhatia", "2014-06-14", "Class 6"),
    ("STU606", "Yashwant Rao", "2014-08-27", "Class 6"),
    ("STU607", "Riya Deshmukh", "2014-09-15", "Class 6"),
    ("STU608", "Kunal Saxena", "2014-10-21", "Class 6"),
    ("STU609", "Navya Pillai", "2014-12-03", "Class 6"),
    # Class 7 (10 students)
    ("STU104", "Ananya Nair", "2013-06-30", "Class 7"),
    ("STU701", "Arjun Khanna", "2013-01-11", "Class 7"),
    ("STU702", "Mehek Agarwal", "2013-02-19", "Class 7"),
    ("STU703", "Pranav Mishra", "2013-04-05", "Class 7"),
    ("STU704", "Suhana Khan", "2013-05-24", "Class 7"),
    ("STU705", "Siddharth Sen", "2013-07-16", "Class 7"),
    ("STU706", "Ira Choudhary", "2013-08-29", "Class 7"),
    ("STU707", "Nikhil Hegde", "2013-09-12", "Class 7"),
    ("STU708", "Zoya Sheikh", "2013-11-08", "Class 7"),
    ("STU709", "Lakshya Sinha", "2013-12-20", "Class 7"),
    # Class 8 (10 students)
    ("STU101", "Aarav Sharma", "2012-04-15", "Class 8"),
    ("STU801", "Tanvi Kulkarni", "2012-01-25", "Class 8"),
    ("STU802", "Harsh Vardhan", "2012-02-14", "Class 8"),
    ("STU803", "Shreya Ghosh", "2012-03-09", "Class 8"),
    ("STU804", "Manav Thakur", "2012-05-28", "Class 8"),
    ("STU805", "Nandini Joshi", "2012-06-17", "Class 8"),
    ("STU806", "Raghavendra Rao", "2012-08-04", "Class 8"),
    ("STU807", "Simran Gill", "2012-09-22", "Class 8"),
    ("STU808", "Varun Dubey", "2012-10-30", "Class 8"),
    ("STU809", "Khushi Pandey", "2012-12-11", "Class 8"),
    # Class 9 (10 students)
    ("STU102", "Diya Patel", "2011-09-22", "Class 9"),
    ("STU901", "Aditya Chauhan", "2011-01-13", "Class 9"),
    ("STU902", "Sneha Krishnan", "2011-02-27", "Class 9"),
    ("STU903", "Kartikeya Soni", "2011-04-18", "Class 9"),
    ("STU904", "Pooja Mahajan", "2011-05-06", "Class 9"),
    ("STU905", "Omkar Pawar", "2011-06-23", "Class 9"),
    ("STU906", "Ritika Rawat", "2011-07-31", "Class 9"),
    ("STU907", "Tushar Bajaj", "2011-10-12", "Class 9"),
    ("STU908", "Lavanya Menon", "2011-11-19", "Class 9"),
    ("STU909", "Samarth Goyal", "2011-12-28", "Class 9"),
    # Class 10 (10 students)
    ("STU103", "Rohan Verma", "2010-01-08", "Class 10"),
    ("STU1001", "Anjali Mukherjee", "2010-02-15", "Class 10"),
    ("STU1002", "Gaurav Shetty", "2010-03-22", "Class 10"),
    ("STU1003", "Muskan Arora", "2010-04-29", "Class 10"),
    ("STU1004", "Nitin Deshpande", "2010-06-07", "Class 10"),
    ("STU1005", "Palak Chawla", "2010-07-19", "Class 10"),
    ("STU1006", "Sameer Qureshi", "2010-08-26", "Class 10"),
    ("STU1007", "Vanshika Jain", "2010-09-14", "Class 10"),
    ("STU1008", "Deepak Tiwari", "2010-11-02", "Class 10"),
    ("STU1009", "Roshni Thomas", "2010-12-16", "Class 10"),
    # Class 11 (10 students)
    ("STU105", "Kabir Singh", "2009-11-19", "Class 11"),
    ("STU1101", "Aishwarya Nair", "2009-01-09", "Class 11"),
    ("STU1102", "Mohit Kashyap", "2009-02-20", "Class 11"),
    ("STU1103", "Neha Kulkarni", "2009-03-15", "Class 11"),
    ("STU1104", "Rahul Chatterjee", "2009-04-24", "Class 11"),
    ("STU1105", "Shruti Bansal", "2009-06-11", "Class 11"),
    ("STU1106", "Utkarsh Yadav", "2009-07-28", "Class 11"),
    ("STU1107", "Vidhi Sethi", "2009-08-13", "Class 11"),
    ("STU1108", "Yuvraj Rathore", "2009-09-30", "Class 11"),
    ("STU1109", "Garima Bhatt", "2009-12-05", "Class 11"),
    # Class 12 (10 students)
    ("STU106", "Meera Iyer", "2008-03-04", "Class 12"),
    ("STU1201", "Abhishek Tripathi", "2008-01-17", "Class 12"),
    ("STU1202", "Bhavna Saxena", "2008-02-28", "Class 12"),
    ("STU1203", "Chetan Narang", "2008-04-12", "Class 12"),
    ("STU1204", "Divya Subramanian", "2008-05-21", "Class 12"),
    ("STU1205", "Eshan Malhotra", "2008-06-16", "Class 12"),
    ("STU1206", "Farah Siddiqui", "2008-08-09", "Class 12"),
    ("STU1207", "Harshit Agrawal", "2008-09-25", "Class 12"),
    ("STU1208", "Kriti Bedi", "2008-10-14", "Class 12"),
    ("STU1209", "Prateek Kulkarni", "2008-11-29", "Class 12"),
]


def seed_if_empty(db_path: str) -> None:
    """Populate preloaded students if the students table is empty."""
    conn = get_connection(db_path)
    try:
        now = datetime.now(timezone.utc).isoformat()
        student_count = conn.execute("SELECT COUNT(*) FROM students").fetchone()[0]
        if student_count == 0:
            conn.executemany(
                """
                INSERT INTO students (student_id, name, dob, class_name, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                [(sid, name, dob, cls, now) for sid, name, dob, cls in SAMPLE_STUDENTS],
            )
            conn.commit()
    finally:
        conn.close()
