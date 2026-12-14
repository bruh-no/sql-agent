import duckdb

con = duckdb.connect("data/tpch.duckdb")
con.sql("INSTALL tpch")
con.sql("LOAD tpch")
con.sql("CALL dbgen(sf = 0.1)")     # sf = scale factor; 0.1 is small (~100 MB)
print(con.sql("SHOW TABLES"))
con.close()