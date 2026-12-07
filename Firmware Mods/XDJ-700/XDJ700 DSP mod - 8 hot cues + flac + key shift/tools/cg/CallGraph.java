// CallGraph.java <out.jsonl> : one JSON line per function: entry, body min/max, size, callees (Ghidra's), literal words
// read by its instructions (pool values: address, size, value)
import ghidra.app.script.GhidraScript;
import ghidra.program.model.listing.*;
import ghidra.program.model.address.*;
import ghidra.program.model.symbol.*;
import ghidra.program.model.mem.*;
import java.io.*;
import java.util.*;

public class CallGraph extends GhidraScript {
    @Override
    public void run() throws Exception {
        String out = getScriptArgs()[0];
        PrintWriter pw = new PrintWriter(new FileWriter(out));
        FunctionManager fm = currentProgram.getFunctionManager();
        Listing listing = currentProgram.getListing();
        Memory mem = currentProgram.getMemory();
        int n = 0;
        for (Function f : fm.getFunctions(true)) {
            AddressSetView body = f.getBody();
            StringBuilder sb = new StringBuilder();
            sb.append("{\"e\":").append(f.getEntryPoint().getOffset());
            sb.append(",\"lo\":").append(body.getMinAddress().getOffset());
            sb.append(",\"hi\":").append(body.getMaxAddress().getOffset());
            sb.append(",\"n\":").append(body.getNumAddresses());
            sb.append(",\"c\":[");
            boolean first = true;
            for (Function c : f.getCalledFunctions(monitor)) {
                if (!first) sb.append(",");
                sb.append(c.getEntryPoint().getOffset());
                first = false;
            }
            sb.append("],\"l\":[");
            first = true;
            InstructionIterator it = listing.getInstructions(body, true);
            while (it.hasNext()) {
                Instruction ins = it.next();
                String mn = ins.getMnemonicString();
                for (Reference r : ins.getReferencesFrom()) {
                    if (!r.getReferenceType().isRead()) continue;
                    Address a = r.getToAddress();
                    if (!a.isMemoryAddress() || !mem.contains(a)) continue;
                    long v;
                    int sz;
                    try {
                        if (mn.startsWith("mov.w")) { v = mem.getShort(a) & 0xffffL; sz = 2; }
                        else if (mn.startsWith("mov.l") || mn.startsWith("mova")) { v = mem.getInt(a) & 0xffffffffL; sz = 4; }
                        else continue;
                    } catch (Exception e) { continue; }
                    if (!first) sb.append(",");
                    sb.append("[").append(ins.getAddress().getOffset()).append(",").append(a.getOffset()).append(",")
                      .append(sz).append(",").append(v).append("]");
                    first = false;
                }
            }
            sb.append("]}");
            pw.println(sb.toString());
            n++;
        }
        pw.close();
        println("CallGraph: " + n + " functions -> " + out);
    }
}
